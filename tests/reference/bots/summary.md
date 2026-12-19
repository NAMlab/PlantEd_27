# Scripted bots on all levels

Written by `tools/bot_runs.py` (plan step 2.3). Seed mass in gram at the end of a full
game (the score; the starting seed counts 0.01 g). Mean over the seeds, range in brackets.
The seed sets the game (starting root shape, issue #35) and the random bot.

| bot | fall_high_nitrate | fall_low_nitrate | spring_high_nitrate | spring_low_nitrate | summer_high_nitrate | summer_low_nitrate |
|---|---|---|---|---|---|---|
| idle | 0.010 (0.010–0.010) | 0.010 (0.010–0.010) | 0.010 (0.010–0.010) | 0.010 (0.010–0.010) | 0.010 (0.010–0.010) | 0.010 (0.010–0.010) |
| random | 9.459 (5.128–14.238) | 0.138 (0.108–0.196) | 9.454 (5.264–14.089) | 0.138 (0.108–0.196) | 9.824 (5.577–14.886) | 0.078 (0.039–0.128) |
| balanced | 3.100 (2.622–3.474) | 0.127 (0.097–0.153) | 3.114 (2.647–3.474) | 0.127 (0.097–0.153) | 3.027 (2.517–3.474) | 0.063 (0.047–0.085) |
| flowers_only | 2.468 (1.377–3.215) | 0.652 (0.439–1.023) | 2.320 (1.291–3.072) | 0.638 (0.427–0.991) | 2.173 (1.239–2.888) | 0.533 (0.369–0.833) |
| nature_like | 6.471 (4.153–8.563) | 0.318 (0.209–0.373) | 6.334 (4.184–8.563) | 0.318 (0.209–0.373) | 5.571 (3.912–7.275) | 0.113 (0.101–0.126) |

Rules (step 2.2) checked at every hour of all 90 games: none broken.

## Bots

- **idle**: Equal sliders, stomata open, no starch use, never buys anything.
- **random**: Random sliders, starch and stomata every hour; a random affordable purchase in 1 of 10 hours.
- **balanced**: Equal sliders; stores starch by day and uses it at night; a leaf a day while two spots stay free, a branch every 4th day (keeping 5 thumbs for water), water every 3rd day; flowers on all free spots from day 12.
- **flowers_only**: Fills every free spot with a flower from the first hour and gives the other organs no share (the game keeps 0.1 %); starch by day, used at night.
- **nature_like**: Arabidopsis-like life history: rosette (leaves, roots), then bolting (stem, branch), then flowers; starch stored by day and used at night; stomata closed at night and at midday under water stress; no watering or fertiliser.
