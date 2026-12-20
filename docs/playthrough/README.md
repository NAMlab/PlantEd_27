# Play-through bug log (step 3.1)

The real game (pygame client + websocket server) was played automatically by
`tools/playthrough.py` with the scripts in `tools/playthrough_scripts.py`: mouse and key
events go into the client like a player's, a screenshot is saved every game day, and crashes,
slow frames and the game state are recorded. The score upload and the high-score download
are replaced by stubs, so nothing reached planted.ipk-gatersleben.de.

    uv run python tools/playthrough.py OUT_DIR --script full_game     # whole season, about 10 min
    uv run python tools/playthrough.py OUT_DIR --script menus         # credits, options, scores
    uv run python tools/playthrough.py OUT_DIR --script watch_hours --fail-at-step 8   # server failure

Played on Windows 10, 1600×900, December 2026, level `summer_low_nitrate` (the only one the
menu offers). The `full_game` run: start → root → sliders → 2 leaves → 2 branches →
watering can → pause menu → fertiliser → stomata → 7 flower purchases → end screen.
The season (600 game hours) took 9.4 min at the fastest speed. No Python exception in the
client or the server during normal play. The final score was 3.74 g with 4 flowers.

Severity: **high** = freezes, wrong score or data leaves the computer; **medium** = the player
is misled or cannot do something; **low** = looks wrong.

## Freezes and timing

| # | Severity | Bug | Evidence | Issue |
|---|---|---|---|---|
| B1 | high | **Fixed in step 3.2.** One failed server step freezes the game for good: the clock keeps running, the plant never changes again, no message. The server drops the connection without an answer; the client's request task fails unseen and its "request running" flag stays set. | `--fail-at-step 8`: masses unchanged for 40 s, server log `connection handler failed`. ![](after_server_failure.jpg) | confirms #16 |
| B2 | medium | **Fixed in step 3.2.** The speed the player picks is undone: the first server answer takes >2 s, the client pauses the clock, and when it resumes it restores the speed from before the pause. A click on "fastest" in the first seconds is lost. | Speed 4800 → 360 within 2 s, every run. | with #16 (same pause code) |
| B3 | low | The client opens a new websocket connection for every request (about 4 per second) and prints every request and answer: 4.6 MB of console output per game. | `client_output.txt` | #47 |

## Score and data

| # | Severity | Bug | Evidence | Issue |
|---|---|---|---|---|
| B4 | high | **Fixed in step 3.3.** The score is uploaded automatically at the end; the "Upload Simulation" button only returns to the menu. | Stub caught `{"name": "Dandy Grinner", "score": 3.744}` before the end screen. | #17 |
| B5 | medium | The end screen shows 3.73 g (sum of the client's flower masses), the uploaded score is 3.744 g (server seed mass). | ![](end.jpg) | #48 |
| B6 | medium | **Fixed in step 3.4.** The title card shows "Score: 29.00000" and the player "Dandy Grinner" from the tracked `options.json`, on every fresh install. | ![](title.jpg) | #26 |
| B7 | medium | **Fixed in step 3.4.** Client game logs go to `../client/data/finished_games/` relative to the working folder, i.e. outside it; the server writes to `./data/finished_games/`. Where logs land depends on where the game was started. | Logs found in the parent of the run folder. | step 3.4 |
| B8 | low | Offline, the Scores screen is just empty: no "no connection" message. Escape does not leave it (it does in Credits and Options). | ![](scores_offline.jpg) | #49 |

## Screen and text

| # | Severity | Bug | Evidence | Issue |
|---|---|---|---|---|
| B9 | medium | The sun and the bees are drawn over the sliders and panels. | ![](day13.jpg) | #50 |
| B10 | medium | The watering can stays on screen for the rest of the game after one use. | Bought on day 17, still there on day 33. ![](day33.jpg) | #51 |
| B11 | low | **Fixed in step 3.4.** Time and temperature run together ("12:1214 °C"); the water bar text overflows its box ("83.0/95.9 MMol"); "MMol" should be "mmol". | day13, day33 | #52 |
| B12 | low | **Fixed in step 3.4.** Plant mass shown as "430.54 x10⁻² gDW" instead of "4.31 g". | day33 | #53 |
| B13 | low | "NOM NOM" labels of several snails pile up on each other. | day33 | #54 |
| B14 | low | **Fixed in step 3.4.** A slider at 0 % shows "00"; the white slider tracks almost vanish against the daytime sky. | day13 | #55 |
| B15 | low | **Fixed in step 3.4.** Typos: "CREDTIS" (title), "Narator" (pause and options). The "QUIT GAME" button overlaps the box border. The hover label at the left edge is cut off ("ant"). | ![](pause.jpg) | #56 |
| B16 | low | **Fixed in step 3.5.** The narrator portrait and voice are "Sir David". | day13 | #18 (step 3.5) |
| B17 | low | **Fixed in step 3.4.** `ui.py:751` `is not 0` warning at every start. | console | #27 |

## Game rules seen in play (already known)

- Only `summer_low_nitrate` can be chosen (#12); flowers cost 0 thumbs (#13).
- Leaves, stem and roots stop at 0.2 g each per organ; "GROWTH BLOCKED: Buy new organs to grow"
  then appears even with 10 free spots, which is correct but sends the player to the shop
  rather than to flowers.

## Not covered yet

- Real mouse and screen sizes other than 1600×900 (the driver replaces the cursor
  position and runs without a window: `--window` shows it), sound, fullscreen, resizing.
- Placing a leaf, branch or flower: the driver's first click after a purchase sometimes
  misses because the game reads the stem distance once per frame; a human's mouse rests
  longer, so this is a driver limitation, not a game bug.
- The Windows build (step 3.6) and other computers.
