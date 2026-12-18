# Reference runs

Recorded behaviour of the simulation **before** the Phase 1 fixes (plan step 1.1).
Every later change to the simulation is compared against these files, so that each
difference is visible and can be explained in its pull request.

## What is here
Two sets of the same runs:
- `game_default/`: the game exactly as it is, with its 1 s solver wall-clock limit.
  Steps that hit the limit (`time_limit` in `solver_status`) depend on machine speed
  and load, so **reruns differ**: up to 9% in seed mass for the flowers run on the
  recording machine. Use it to see the current behaviour, not for exact comparison.
- `solver_limit_60s/`: the same runs with the limit raised to 60 s by the runner
  (the game code is unchanged). This is the baseline for comparisons and for the
  solver fix (issue #3). Reruns differ by at most 0.15% in organ and seed mass and
  0.5% in the starch pool (flowers and random runs, repeated once). They are not exactly identical, because
  1-2 steps per 25-day game still hit even the 60 s limit; most steps take under 1 s.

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
uv run python tools/reference_runs.py compare                 # all runs, about 40 min
uv run python tools/reference_runs.py compare --only summer_low_nitrate__balanced
uv run python tools/reference_runs.py record                  # replace the reference (only on purpose)
```
Add `--solver-limit 60` to work with `solver_limit_60s/`.
`compare` prints the largest relative difference per variable. `SAME` means within 1e-6
(`--tolerance` changes this). Until issue #3 is fixed, differences below about 0.5%
in `solver_limit_60s/` are run-to-run noise.

## Known limits of this reference
- `game_default/` is not exactly repeatable (see above). Run comparisons on an
  otherwise idle machine.
- Each run is a first game in a fresh process. A second game in the same process
  behaves differently (issue #4) and is not part of the reference.
- Short runs (24 h) without any limited step were identical when repeated.
- With the 60 s limit, the 25-day games took 7-23 min each (about 85 min for the set).
  Some steps take up to 60 s before stopping, so the solver seems to get stuck on them
  rather than just being slow. This is input for plan step 1.2.
