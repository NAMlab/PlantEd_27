# PlantEd: notes for Claude Code

PlantEd is a serious game about plant growth. A pygame client talks over websockets
(`localhost:8765`) to a server that runs a dynamic flux balance model (COBRApy, SBML,
about 3700 reactions) of an Arabidopsis-like plant. The player allocates resources
to leaves, stem, roots and flowers; the score is the seed mass at the end of the season.

## Layout
- `src/PlantEd/client/`: pygame client. `start.py` starts server and client together.
- `src/PlantEd/server/`: simulation. `simulation.py` is the core (`Simulation`, `run_game`):
  no network, files or score upload. `game.py` adds the log file and score upload for
  the websocket `server.py`. Also `dynamic_model.py` (metabolic model and solver),
  `plant.py` (organs), `environment.py`, `weather.py`.
- `src/PlantEd/constants.py`: the one source for values client and server share (season
  days, costs, amounts, grid size, start values). `config.py`: client display only
  (screen, colours, sounds); `tests/unit/test_constants.py` checks no name is in both.
- `src/PlantEd/bots/`: scripted bots (`BOTS`, `run_bot`: idle, random, balanced,
  flowers_only, nature_like) and the rule checker (`rules.CheckedGame`). All bots on all
  levels: `uv run python tools/bot_runs.py` (about 10 min, `tests/reference/bots/`).
- `src/PlantEd/data/`: SBML model, weather data, images, sounds.
- `src/PlantEd/paths.py`: the user's data folder (settings, game logs, model cache);
  nothing is written into the package. `PLANTED_DATA_DIR` overrides it (tests do this
  in `tests/conftest.py`). The packaged `options.json` holds defaults only.
- `src/PlantEd/tests/`: `unit/` (plant, soil, weather, metabolic model, core, constants),
  `rules/` (rules checked at every step of whole games: no negative pools, mass, water and
  nitrate balance, no growth without resources, reproducible) and `integration/` (real
  websocket server). Run: `uv run pytest src/PlantEd/tests` (about 6 min).
  GitHub Actions (`.github/workflows/tests.yml`) runs each folder on Linux and Windows for
  every pull request and push to main (about 4 min).
  A known bug gets a `xfail(strict=True)` test naming it, so fixing it makes the test pass.
- Windows build: `uv run --group build python tools/build_windows.py` (PyInstaller,
  `packaging/PlantEd.spec`; it then starts the built exe and plays a few steps). Installer:
  `packaging/installer.iss` (Inno Setup), built by the "Windows build" workflow.
- Narrator: texts in `narration.json`, shown as text; optional voice files in
  `data/assets/narration/<language>/<tag>.ogg` (README there, `tools/narration_status.py`).

## Run
- One command (installs Python 3.11 and the locked packages on first use): `uv run planted`
- Server only: `uv run planted-server`
- Without a window (for checks): set `SDL_VIDEODRIVER=dummy` and `SDL_AUDIODRIVER=dummy`.
- Dependencies: edit `pyproject.toml`, then `uv lock` and
  `uv export --no-hashes --no-dev --no-emit-project -o requirements.txt`.

## Working rules
- Work follows the project plan, one step at a time.
- One branch and one pull request per step, branch name `step-<number>-<short-name>`.
  The project owner reviews and merges; Claude never merges and never pushes to `main`.
- Each pull request states what changed, how it was checked, and which plan step or
  finding it addresses.
- Simulation changes need a test or a before/after comparison of a headless game
  with a fixed seed: `uv run python tools/reference_runs.py compare` against
  `tests/reference/highs/` (see its README). Every difference must be explained in the pull
  request; re-record the reference only on purpose. Report results honestly,
  including failed checks.
- Biological parameters may be tuned for gameplay but must stay within the literature
  range. Every deviation goes into the "game scaling" table with source and reason.
- Score = seed mass, for human players and bots alike.
- Never trigger a score upload to `planted.ipk-gatersleben.de` from tests or bots: they
  use `server/simulation.py` (`Simulation` or `run_game`), not `server/game.py`.
  The game uploads only when the player presses "Upload score" on the end screen
  (request `upload_score`, issue #17). `tests/conftest.py` makes every HTTP call in a
  test fail; `tools/playthrough.py` replaces the upload with a stub.
- Do not add material imitating real people (no voice cloning; the old "Sir David" narrator
  was removed in step 3.5).
- User-facing text will be translated into English, German and Polish: keep strings
  out of logic code where possible.

## Known pitfalls
- Fluxes are tiny (about 1e-7 to 1e-5), close to solver tolerances. `server/flux_problem.py`
  scales all bounds by 1000 so the default tolerances are accurate; do not change the
  scale or the tolerances without re-checking accuracy and speed (see the comments there).
- Randomness: everything random in a game must come from `Simulation(seed=...)` (`.rng`),
  never from the global `random` or `np.random`, so games are reproducible and do not
  influence each other (`tests/unit/test_game_isolation.py`). The weather has its own
  seed per level.
- Ports: `planted` gives each game its own free port (`client/start.py`, or `PLANTED_PORT`);
  `planted-server` and `tools/playthrough.py` use 8765. Tests that start a server must use a
  free port, or they take over a game or play-through running on the same computer.
- Client and server (issue #16): every request gets an answer, errors as `{"error": ...}`
  (`server/server.py`). The client (`client/connection.py`) resends a request that got no
  answer, but stops the game after an error answer: a failed step may be half-applied.
  The clock (`client/utils/gametime.py`) pauses per reason ("player", "server",
  "connection"); change the speed with `choose_speed`, never `set_speed`.
  Fault runs: `tools/playthrough.py OUT --script fault --fail-at-step 8` or `--drop-steps 8,9`.
- The random shape of the first root strongly changes the outcome (up to 1.8x seed
  mass with the same inputs): compare runs only with the same seed.
