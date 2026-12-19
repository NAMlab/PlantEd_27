# Reference runs

Recorded behaviour of the simulation, so that every change to it is compared against
these files and each difference can be explained in its pull request.

## Sets
- **`highs/`: the current reference** (plan steps 1.2 to 1.4). The game solves with
  HiGHS directly, with no wall-clock limit, and all its randomness comes from
  the seed 42 (`Simulation(seed=42)`, the core without server or files since step 1.6;
  its runs are identical to the recorded ones). Reruns are **bit-identical**: all 9 runs repeated with zero
  difference, also several games in one process. Every step was optimal; the slowest
  step took 0.8 s, and the whole set takes about 2.5 min.
  Re-recorded in step 1.3 (the starting root now comes from the seed) and in step 1.4
  (mass balance, frost and rain fixes); see below.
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
  solver status and objective, wall-clock time of the step, and (since step 1.4)
  `biomass_overflow`: gram of new biomass so far that fit into no organ because all
  organs of that type were full.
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

## Step 1.2: old solver vs `highs/` as first recorded (final values)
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

## Step 1.3: starting root from the seed (final values, change in the re-recording)
Before step 1.3 the shape of the first root came from Python's global random
generator, so it depended on what ran earlier in the process (in a fresh process:
on import order). Now it comes from the game seed. With seed 42 the plant gets a
root that reaches less soil water (446 instead of 1411 units available in the first
hour), so the plants are smaller. Weather is unchanged (all weather values identical).

| Run | leaf | stem | root | seed | starch pool | water pool |
|---|---|---|---|---|---|---|
| summer_low_nitrate idle | -68.7% | -62.2% | -60.2% | 0 | 0 | -61.5% |
| summer_low_nitrate balanced | -66.3% | -59.3% | -52.1% | -37.1% | +6.0% | -59.1% |
| summer_low_nitrate flowers | -59.9% | -63.1% | -51.8% | -73.6% | +278% | -64.2% |
| summer_low_nitrate random | 0 | -14.0% | -14.1% | -15.0% | -2.4% | -13.2% |
| summer_high_nitrate balanced | -31.9% | 0 | 0 | -38.2% | -0.2% | -22.4% |
| spring_low_nitrate balanced | -60.6% | -48.6% | -48.6% | 0 | -0.5% | -50.2% |
| spring_high_nitrate balanced | -38.7% | 0 | 0 | -45.8% | 0 | -26.8% |
| fall_low_nitrate balanced | -60.6% | -48.6% | -48.6% | 0 | -0.5% | -50.2% |
| fall_high_nitrate balanced | -31.9% | 0 | 0 | -38.2% | -0.2% | -22.4% |

## Step 1.4: mass balance, frost and rain (final values, change in the re-recording)
- **Mass balance (#6):** when an organ reached its maximum, most of its share of new
  biomass disappeared instead of going to the other organs of that type. Now it is
  passed on, and biomass that fits into no organ is counted in `biomass_overflow`.
  Effect on these runs: at most 6e-6 (the case is rare with these strategies).
  Overflow at the end: 0.0078 g in the 7-day high-nitrate runs (about 1% of plant mass;
  full organs still get the minimum 0.1% allocation), 0.002 g in the random run, else 0.
- **Frost (#7):** the vapour table was read from the wrong end below 0 °C. It is
  replaced by the Magnus formula (matches the table within 0.41% from 0 to 39 °C) and
  uses the exact temperature instead of whole degrees. Effect: at most 0.4% in organ
  masses during the runs; frost hours are mostly at night, with stomata closed.
- **Rain (#9):** rain filled the top soil cells up to 17x their maximum (summer).
  Now capped; the rest runs off. Main effect: the random run (seed -5.6%), and the
  plant's water pool up to 22% lower during that run.

| Run | leaf | stem | root | seed | starch pool | water pool |
|---|---|---|---|---|---|---|
| summer_low_nitrate idle | -0.16% | -0.12% | -0.12% | 0 | 0 | -0.12% |
| summer_low_nitrate balanced | 0 | 0 | 0 | 0 | -3.9% | 0 |
| summer_low_nitrate flowers | -0.05% | -0.06% | -0.04% | -0.08% | -10.1% | -0.06% |
| summer_low_nitrate random | 0 | -4.7% | -4.6% | -5.6% | -0.6% | -4.7% |
| the 5 balanced 7-day runs | 0 | 0 | 0 | 0 | 0 | 0 |

(0 means below 0.01%. Starch pool changes are expected to be large for small causes,
see "Known limits".)

## Known limits
- **Water uptake, light use and starch use are not unique by day.** At the optimum of
  a daytime step, water uptake can be anywhere between about 0.0014 and 0.45, photon
  uptake between 0.016 and 40, and starch use between 0 and its maximum, all with the
  same growth. The solver picks one of them, so the **starch and water pools depend on
  solver details** (this is most of the starch difference above). Night steps are
  unique. Fixing this needs a modelling decision (a second objective, for example
  minimal uptake), which is not part of the solver fix.
- Results depend strongly on the seed: it sets the random shape of the starting root,
  which decides how much soil water the plant reaches. With the same inputs, 10 seeds
  gave up to 1.8x difference in seed mass (balanced strategy). Compare only runs with
  the same seed.
