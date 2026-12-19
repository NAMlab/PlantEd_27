"""Linear program of the PlantEd metabolic model, solved directly with HiGHS.

The COBRApy model is read once. Each game step only changes a few bounds, the
transfer-reaction coefficients that scale with organ masses, and the allocation
ratio constraints. HiGHS keeps the problem and the last optimal basis in
memory, so a step is a warm-started re-solve instead of a rebuild.

There is no wall-clock limit: a solve gives the same result on fast and slow
computers. As a safety net there is a simplex iteration limit, which is
deterministic. A step without an optimal solution is reported, never used.
"""
from dataclasses import dataclass

import highspy
import numpy as np

# Safety net only; typical warm-started steps need far fewer iterations.
ITERATION_LIMIT = 1_000_000
# Fluxes in this model are tiny (about 1e-7 to 1e-5), close to the absolute solver
# tolerances (1e-7). Unscaled, the optimum of the first game step was off by 0.7% (GLPK as
# the game used it before), 36% (GLPK default simplex) or 1.7% (HiGHS); night steps were still off by about 2% even with
# tolerances of 1e-9. The problem is homogeneous apart from the bounds, so multiplying
# every bound by SCALE multiplies the solution by SCALE exactly: HiGHS solves the scaled
# problem and the fluxes are divided back. With SCALE 1000 and the default tolerances,
# dual simplex, primal simplex and interior point agreed to about 1e-6 on every checked
# step. Do not also tighten the tolerances: SCALE 1000 with 1e-9 made some warm-started
# steps take minutes or end with unknown status.
FEASIBILITY_TOLERANCE = 1e-7
SCALE = 1000.0


@dataclass
class SolveResult:
    status: str  # "optimal" or the HiGHS model status
    objective: float
    fluxes: dict  # reaction id -> flux, only for the reactions asked for
    retried: bool = False

    @property
    def optimal(self):
        return self.status == "optimal"


class FluxProblem:
    def __init__(self, cobra_model, objective_reactions, ratio_reactions):
        """
        objective_reactions: reaction ids whose sum is maximised.
        ratio_reactions: reaction ids that get pairwise allocation constraints
            (one row per pair, switched on and off with set_ratios).
        """
        self.reaction_ids = [r.id for r in cobra_model.reactions]
        self.col = {rid: i for i, rid in enumerate(self.reaction_ids)}
        self.met_ids = [m.id for m in cobra_model.metabolites]
        self.row = {mid: i for i, mid in enumerate(self.met_ids)}
        self.lower = np.array([r.lower_bound for r in cobra_model.reactions], dtype=float)
        self.upper = np.array([r.upper_bound for r in cobra_model.reactions], dtype=float)

        h = highspy.Highs()
        h.setOptionValue("output_flag", False)
        h.setOptionValue("threads", 1)  # same result on every machine
        h.setOptionValue("simplex_iteration_limit", ITERATION_LIMIT)
        h.setOptionValue("time_limit", float("inf"))
        h.setOptionValue("primal_feasibility_tolerance", FEASIBILITY_TOLERANCE)
        h.setOptionValue("dual_feasibility_tolerance", FEASIBILITY_TOLERANCE)
        inf = highspy.kHighsInf
        n = len(self.reaction_ids)
        cost = np.zeros(n)
        for rid in objective_reactions:
            cost[self.col[rid]] = 1.0
        h.addVars(n, self.lower * SCALE, self.upper * SCALE)
        h.changeColsCost(n, np.arange(n, dtype=np.int32), cost)
        h.changeObjectiveSense(highspy.ObjSense.kMaximize)

        # Steady state: S v = 0, one row per metabolite.
        starts, index, value = [], [], []
        for met in cobra_model.metabolites:
            starts.append(len(index))
            for reaction in met.reactions:
                index.append(self.col[reaction.id])
                value.append(reaction.metabolites[met])
        m = len(self.met_ids)
        zeros = np.zeros(m)
        h.addRows(m, zeros, zeros, len(index), np.array(starts, dtype=np.int32),
                  np.array(index, dtype=np.int32), np.array(value, dtype=float))

        # Allocation ratio rows, all switched off (no coefficients) at the start.
        self.ratio_reactions = list(ratio_reactions)
        self.ratio_row = {}
        k = len(self.ratio_reactions)
        for i in range(k):
            for j in range(i + 1, k):
                self.ratio_row[(i, j)] = h.getNumRow()
                h.addRow(0.0, 0.0, 0, np.array([], dtype=np.int32), np.array([], dtype=float))
        self.highs = h
        self._inf = inf
        self.last_result = None

    # ------------------------------------------------------------ changes
    def set_bounds(self, reaction_id, bounds):
        c = self.col[reaction_id]
        lb, ub = float(bounds[0]), float(bounds[1])
        if lb != self.lower[c] or ub != self.upper[c]:
            self.lower[c], self.upper[c] = lb, ub
            self.highs.changeColBounds(c, lb * SCALE, ub * SCALE)

    def get_bounds(self, reaction_id):
        c = self.col[reaction_id]
        return self.lower[c], self.upper[c]

    def set_coefficient(self, metabolite_id, reaction_id, value):
        self.highs.changeCoeff(self.row[metabolite_id], self.col[reaction_id], float(value))

    def set_ratios(self, weights):
        """weights[i] = organ mass / percentage, or None if that reaction is switched off.

        For every pair (i, j) with both weights set: v_i * w_i - v_j * w_j = 0,
        i.e. the fluxes per gram are split in the chosen percentages.
        """
        for (i, j), r in self.ratio_row.items():
            ci, cj = self.col[self.ratio_reactions[i]], self.col[self.ratio_reactions[j]]
            on = weights[i] is not None and weights[j] is not None
            self.highs.changeCoeff(r, ci, float(weights[i]) if on else 0.0)
            self.highs.changeCoeff(r, cj, -float(weights[j]) if on else 0.0)

    # ------------------------------------------------------------ solve
    def solve(self, wanted):
        """Maximise the objective. Returns fluxes of the reactions in `wanted`."""
        result = self._run(wanted)
        if not result.optimal:
            # Retry once from scratch: a stale warm start can stall the simplex.
            self.highs.clearSolver()
            result = self._run(wanted)
            result.retried = True
        self.last_result = result
        return result

    def _run(self, wanted):
        h = self.highs
        h.run()
        status = h.getModelStatus()
        if status != highspy.HighsModelStatus.kOptimal:
            return SolveResult(h.modelStatusToString(status), float("nan"),
                               {rid: 0.0 for rid in wanted})
        x = h.getSolution().col_value
        return SolveResult("optimal", h.getInfo().objective_function_value / SCALE,
                           {rid: x[self.col[rid]] / SCALE for rid in wanted})
