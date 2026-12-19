# Reference runs

Recorded behaviour of the simulation, so that every change to it is compared against
these files and each difference can be explained in its pull request.

## Sets
- **`highs/`: the current reference** (plan step 1.2). The game solves with HiGHS
  directly, with no wall-clock limit. Reruns are **bit-identical**: all 9 runs
  repeated with zero difference. Every step was optimal; the slowest step took 0.8 s,
  and the whole set took about 2.5 min.
- `solver_limit_60s/` (history, plan step 1.1): the old COBRApy/GLPK solver with its
  limit raised to 60 s by the runner. Reruns differed by up to 0.15% in organ and seed
  mass and 0.5% in the starch pool. 1-2 steps per 25-day game still hit the limit.
  About 85 min for the set.
- `game_default/` (history, plan step 1.1): the old game exactly as it was, with its
  1 s solver limit. Steps that hit the limit depended on machine speed, so reruns
  differed by up to 9% in seed mass.

Each set has:
- `<level>__<strategy>.csv`: one row per simulated hour: organ masses, organ counts,
  starch and water pools, available nitrate and water, weather, green thumbs,
  solver status and objective, and wall-clock time of the step.
- `summary.json`: final values, solver status counts, run time, and the environment
  (git commit, Python and COBRApy versions, CPU) the files were recorded with.

## Runs
| Level | Strategies | Length |
|---|---|---|
| `summer_low_nitrate` (the level the client plays) | idle, balanced, flowers, random | 600 h (25 days) |
| the other five levels | balanced | 168 h (7 days) |

Strategies (defined in `tools/reference_runs.py`):
- **idle**: no player input.
- **balanced**: 40/30/30 % to leaf/stem/root, starch stored by day and used at night,
  stomata closed at night; buys leaves, then flowers.
- **flowers**: buys a flower whenever there is space.
- **random**: random allocation and shop actions from a seeded generator.

All runs use random seed 42, run one game per process and one process at a time.

## Use
```
uv run python tools/reference_runs.py compare                 # all runs, about 3 min
uv run python tools/reference_runs.py compare --only summer_low_nitrate__balanced
uv run python tools/reference_runs.py record                  # replace highs/ (only on purpose)
```
`compare` prints the largest relative difference per variable. `SAME` means within 1e-6
(`--tolerance` changes this). Since `highs/` is bit-identical on rerun, any difference
comes from the change being tested. Results on another CPU or HiGHS version may differ
in the last digits; record the machine in the pull request if so.

## Old solver vs `highs/` (final values)
| Run | leaf | stem | root | seed | starch pool | water pool |
|---|---|---|---|---|---|---|
| summer_low_nitrate idle | -1.3% | -1.2% | 0 | 0 | 0 | -0.8% |
| summer_low_nitrate balanced | -2.7% | -2.4% | 0 | -5.7% | -17.5% | -2.0% |
| summer_low_nitrate flowers | -3.9% | -4.1% | -3.4% | -5.0% | -25.5% | -4.3% |
| summer_low_nitrate random | 0 | -2.9% | -4.6% | -7.3% | -1.2% | -5.5% |
| summer_high_nitrate balanced | -1.8% | 0 | 0 | -1.9% | -0.1% | -1.2% |
| spring_low_nitrate balanced | -1.1% | -0.9% | -0.9% | 0 | -0.6% | -0.9% |
| spring_high_nitrate balanced | -0.8% | 0 | 0 | -0.8% | 0 | -0.6% |
| fall_low_nitrate balanced | -1.1% | -0.9% | -0.9% | 0 | -0.6% | -0.9% |
| fall_high_nitrate balanced | -1.8% | 0 | 0 | -1.9% | -0.1% | -1.2% |

Why they differ: the old solver was itself inaccurate. On the first step of a game,
GLPK as the game used it overestimated growth by 0.7% compared with an exact
rational solve. The new settings agree with dual simplex, primal simplex and interior
point to about 1e-6 on every step checked. Small per-step errors add up over 25 days.
No organ grew more than before, which fits a solver that overestimated growth.

## Known limits
- **Water uptake, light use and starch use are not unique by day.** At the optimum of
  a daytime step, water uptake can be anywhere between about 0.0014 and 0.45, photon
  uptake between 0.016 and 40, and starch use between 0 and its maximum, all with the
  same growth. The solver picks one of them, so the **starch and water pools depend on
  solver details** (this is most of the starch difference above). Night steps are
  unique. Fixing this needs a modelling decision (a second objective, for example
  minimal uptake), which is not part of the solver fix.
- Each run is a first game in a fresh process. Plan step 1.3 checks several games in
  one process.
