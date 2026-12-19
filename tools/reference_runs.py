"""Reference runs of the PlantEd simulation (plan steps 1.1 and 1.2).

Runs the server-side game without client, network or score upload, with fixed
player strategies and fixed random seeds, and records every simulated hour.
Each game runs in its own process, one after the other.

Usage (from the repository root):
    uv run python tools/reference_runs.py record            # all runs -> tests/reference/highs/
    uv run python tools/reference_runs.py compare           # rerun all and compare with highs/
    uv run python tools/reference_runs.py compare --only summer_low_nitrate__idle
    uv run python tools/reference_runs.py one LEVEL STRATEGY HOURS SEED OUT.csv

Since step 1.2 the game solves with HiGHS directly, without a wall-clock limit,
so results do not depend on machine speed. --solver-limit only works with the
old COBRApy/GLPK solver (before step 1.2); it produced
tests/reference/game_default/ (1 s limit) and solver_limit_60s/, kept as history.
"""
import argparse
import contextlib
import csv
import io
import json
import os
import platform
import random
import subprocess
import sys
import tempfile
import time
import warnings
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REF_DIR = ROOT / "tests" / "reference"

from PlantEd.constants import GAME_DAYS

# (level, strategy, hours). Full games (GAME_DAYS) on the default level, one week on the others,
# and a repeat of one run to document run-to-run reproducibility.
FULL_GAME_HOURS = GAME_DAYS * 24
RUNS = [
    ("summer_low_nitrate", "idle", FULL_GAME_HOURS),
    ("summer_low_nitrate", "balanced", FULL_GAME_HOURS),
    ("summer_low_nitrate", "flowers", FULL_GAME_HOURS),
    ("summer_low_nitrate", "random", FULL_GAME_HOURS),
    ("summer_high_nitrate", "balanced", 168),
    ("spring_low_nitrate", "balanced", 168),
    ("spring_high_nitrate", "balanced", 168),
    ("fall_low_nitrate", "balanced", 168),
    ("fall_high_nitrate", "balanced", 168),
]
SEED = 42
COLUMNS = [
    "hour", "leaf_mass", "stem_mass", "root_mass", "seed_mass", "n_leaves", "n_branches",
    "n_roots", "n_seeds", "starch_pool", "water_pool", "nitrate_available", "water_available",
    "temperature", "humidity", "precipitation", "green_thumbs", "solver_status",
    "solver_objective", "step_seconds", "biomass_overflow",
]
COMPARE_COLUMNS = ["leaf_mass", "stem_mass", "root_mass", "seed_mass", "starch_pool", "water_pool"]


# ---------------------------------------------------------------- strategies
def message(leaf=0, stem=0, root=0, starch=0, stomata=True, **shop):
    actions = dict(buy_watering_can=None, buy_nitrate=None, buy_leaf=None,
                   buy_branch=None, buy_root=None, buy_seed=None)
    actions.update(shop)
    return dict(delta_t=3600,
                growth_percentages=dict(leaf_percent=leaf, stem_percent=stem, root_percent=root,
                                        seed_percent=0, starch_percent=starch, stomata=stomata),
                shop_actions=actions)


def is_night(hour):
    return not 8 <= hour % 24 < 20


def idle(game, hour, rng):
    """No player input at all."""
    return message()


def balanced(game, hour, rng):
    """Even growth, starch at night, buys leaves then flowers when there is space."""
    shop = {}
    if game.plant.get_free_spots() > 0 and hour > 48:
        shop = dict(buy_leaf=1) if len(game.plant.leafs) < 6 else dict(buy_seed=1)
    return message(40, 30, 30, -50 if is_night(hour) else 20, not is_night(hour), **shop)


def flowers(game, hour, rng):
    """Buys a flower whenever there is space (flowers currently cost nothing, issue #13)."""
    return message(20, 60, 20, -100 if is_night(hour) else 0, True,
                   buy_seed=1 if game.plant.get_free_spots() > 0 else None)


def random_player(game, hour, rng):
    """Random allocation and random shop actions, from a seeded generator."""
    shop = rng.choice([
        {}, {}, {}, dict(buy_leaf=1), dict(buy_branch=1), dict(buy_seed=1),
        dict(buy_root={"directions": [[rng.gauss(0, 0.4), 1]]}),
        dict(buy_watering_can=dict(cells=[0.05] * 20)),
        dict(buy_nitrate=dict(cells=[[i, 0, 0.05] for i in range(20)])),
    ])
    weights = [rng.random() * 100 for _ in range(3)]
    total = sum(weights)
    return message(*[100 * w / total for w in weights], rng.uniform(-100, 100), rng.random() < 0.5, **shop)


STRATEGIES = {"idle": idle, "balanced": balanced, "flowers": flowers, "random": random_player}


# ---------------------------------------------------------------- one game
def run_one(level, strategy, hours, seed, out, solver_limit=None):
    """Play one game in this process and write one CSV row per simulated hour."""
    warnings.filterwarnings("ignore")
    out = Path(out).resolve()
    # No global seeding on purpose: the game's randomness comes from Game(seed=...) only
    # (plan step 1.3), so leftover use of the global generators would show as differences.

    from PlantEd.server.dynamic_model import DynamicModel
    from PlantEd.server.game import Game

    solver = {}
    original_simulate = DynamicModel.simulate

    def simulate(self, *args, **kwargs):
        result = original_simulate(self, *args, **kwargs)
        if hasattr(self, "lp"):  # direct HiGHS solver (from plan step 1.2)
            solver["status"] = self.solver_status
            solver["objective"] = self.lp.last_result.objective
        else:  # COBRApy with GLPK (before step 1.2)
            solver["status"] = self.model.solver.status
            try:
                solver["objective"] = self.model.solver.objective.value
            except Exception:
                solver["objective"] = float("nan")
        return result

    DynamicModel.simulate = simulate
    rng = random.Random(seed)
    play = STRATEGIES[strategy]
    rows, error = [], None

    # The game writes logs to ./data/finished_games: keep them out of the repository.
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp, contextlib.chdir(tmp), \
            contextlib.redirect_stdout(io.StringIO()):
        game = Game("reference", "cow", level, seed=seed)
        if solver_limit:
            if not hasattr(game.model, "model"):
                raise SystemExit("--solver-limit only applies to the old GLPK solver (before step 1.2)")
            game.model.model.solver.configuration.timeout = int(solver_limit)  # GLPK needs int
        for hour in range(hours):
            solver.clear()
            start = time.perf_counter()
            try:
                state = game.update(play(game, hour, rng))
            except Exception as exc:  # keep the rows recorded so far
                error = f"hour {hour}: {type(exc).__name__}: {exc}"
                break
            seconds = time.perf_counter() - start
            p, env = game.plant, state["environment"]
            rows.append([
                hour + 1, p.leaf_mass, p.stem_mass, p.root_mass, p.seed_mass, len(p.leafs),
                len(p.branches), len(p.roots), len(p.seeds), p.starch_pool, p.water_pool,
                state["nitrate_available"], state["water_available"], env["temperature"],
                env["humidity"], env["precipitation"], state["green_thumbs"],
                solver.get("status", ""), solver.get("objective", ""), round(seconds, 3),
                sum(getattr(p, "biomass_overflow", {}).values()),  # gram that fit no organ (step 1.4)
            ])
        game.log.model_file.close()  # the game never closes its log file

    with open(out, "w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(COLUMNS)
        writer.writerows([[f"{v:.10g}" if isinstance(v, float) else v for v in r] for r in rows])
    return error


def run_in_subprocess(level, strategy, hours, seed, out, solver_limit=None):
    cmd = [sys.executable, __file__, "one", level, strategy, str(hours), str(seed), str(out)]
    if solver_limit:
        cmd += ["--solver-limit", str(solver_limit)]
    start = time.time()
    proc = subprocess.run(cmd, capture_output=True, text=True)
    error = proc.stdout.strip().splitlines()[-1] if proc.stdout.strip() else ""
    if proc.returncode != 0:
        error = proc.stderr.strip().splitlines()[-1] if proc.stderr.strip() else f"exit {proc.returncode}"
    return (error if error and error != "ok" else None), round(time.time() - start)


def read_csv(path):
    with open(path) as f:
        return list(csv.DictReader(f))


def summarise(rows):
    last = rows[-1] if rows else {}
    statuses = {}
    for r in rows:
        statuses[r["solver_status"]] = statuses.get(r["solver_status"], 0) + 1
    return dict(hours=len(rows), final={c: float(last[c]) for c in COMPARE_COLUMNS} if last else {},
                solver_status=statuses)


def name_of(level, strategy):
    return f"{level}__{strategy}"


def ref_dir(solver_limit):
    return REF_DIR / (f"solver_limit_{solver_limit:g}s" if solver_limit else "highs")


def environment_info():
    import cobra
    commit = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    dirty = bool(subprocess.run(["git", "status", "--porcelain", "src"], cwd=ROOT,
                                capture_output=True, text=True).stdout.strip())
    return dict(commit=commit, source_changed_since_commit=dirty, python=platform.python_version(),
                cobra=cobra.__version__, platform=platform.platform(), processor=platform.processor(),
                cpu_count=os.cpu_count(), date=time.strftime("%Y-%m-%d %H:%M"), seed=SEED)


# ---------------------------------------------------------------- record / compare
def record(only, solver_limit):
    folder = ref_dir(solver_limit)
    folder.mkdir(parents=True, exist_ok=True)
    summary_path = folder / "summary.json"
    summary = json.loads(summary_path.read_text()) if summary_path.exists() and only else {}
    summary["environment"] = environment_info()
    summary["solver_time_limit_s"] = solver_limit or "none (HiGHS, since step 1.2)"
    runs = summary.setdefault("runs", {})
    for level, strategy, hours in RUNS:
        name = name_of(level, strategy)
        if only and name not in only:
            continue
        out = folder / f"{name}.csv"
        error, seconds = run_in_subprocess(level, strategy, hours, SEED, out, solver_limit)
        rows = read_csv(out) if out.exists() else []
        runs[name] = dict(level=level, strategy=strategy, hours_requested=hours, seconds=seconds,
                          error=error, **summarise(rows))
        print(f"{name:40s} {seconds:5d}s  error={error}  {runs[name]['final']}", flush=True)
        summary_path.write_text(json.dumps(summary, indent=2))


def compare(only, tolerance, solver_limit):
    """Rerun the reference matrix and report relative differences to the stored reference."""
    folder = ref_dir(solver_limit)
    worst = 0.0
    with tempfile.TemporaryDirectory() as tmp:
        for level, strategy, hours in RUNS:
            name = name_of(level, strategy)
            if only and name not in only:
                continue
            ref_file = folder / f"{name}.csv"
            if not ref_file.exists():
                print(f"{name}: no reference file")
                continue
            out = Path(tmp) / f"{name}.csv"
            error, seconds = run_in_subprocess(level, strategy, hours, SEED, out, solver_limit)
            ref, new = read_csv(ref_file), read_csv(out)
            diffs = {}
            for c in COMPARE_COLUMNS:
                d = 0.0
                for a, b in zip(ref, new):
                    x, y = float(a[c]), float(b[c])
                    d = max(d, abs(x - y) / max(abs(x), 1e-9))
                diffs[c] = d
            biggest = max(diffs.values())
            worst = max(worst, biggest)
            flag = "SAME" if biggest <= tolerance and len(ref) == len(new) else "DIFFERENT"
            print(f"{name:40s} {flag:9s} hours {len(new)}/{len(ref)}  max rel. diff "
                  + " ".join(f"{c}={v:.2g}" for c, v in diffs.items())
                  + (f"  error={error}" if error else ""), flush=True)
    return worst


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="cmd", required=True)
    for c in ("record", "compare"):
        p = sub.add_parser(c)
        p.add_argument("--only", nargs="*", help="run names, e.g. summer_low_nitrate__idle")
        p.add_argument("--solver-limit", type=int, default=None, help="solver wall-clock limit in s")
        if c == "compare":
            p.add_argument("--tolerance", type=float, default=1e-6)
    one = sub.add_parser("one")
    one.add_argument("level")
    one.add_argument("strategy", choices=STRATEGIES)
    one.add_argument("hours", type=int)
    one.add_argument("seed", type=int)
    one.add_argument("out")
    one.add_argument("--solver-limit", type=int, default=None)
    args = parser.parse_args()
    if args.cmd == "one":
        error = run_one(args.level, args.strategy, args.hours, args.seed, args.out, args.solver_limit)
        print(error or "ok")
    elif args.cmd == "record":
        record(args.only, args.solver_limit)
    else:
        compare(args.only, args.tolerance, args.solver_limit)


if __name__ == "__main__":
    main()
