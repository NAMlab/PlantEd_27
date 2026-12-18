# PlantEd: notes for Claude Code

PlantEd is a serious game about plant growth. A pygame client talks over websockets
(`localhost:8765`) to a server that runs a dynamic flux balance model (COBRApy, SBML,
about 3700 reactions) of an Arabidopsis-like plant. The player allocates resources
to leaves, stem, roots and flowers; the score is the seed mass at the end of the season.

## Layout
- `src/PlantEd/client/`: pygame client. `start.py` starts server and client together.
- `src/PlantEd/server/`: simulation. `dynamic_model.py` (metabolic model and solver),
  `plant.py` (organs), `environment.py`, `weather.py`, `game.py`, `server.py`.
- `src/PlantEd/constants.py`, `config.py`: game constants (keep them in one place).
- `src/PlantEd/data/`: SBML model, weather data, images, sounds.
- `src/PlantEd/tests/`: tests (mostly placeholders for now).
- `src/PlantEd/game.spec`: PyInstaller build for Windows.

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
  `tests/reference/solver_limit_60s/` with `--solver-limit 60` (see its README). Every difference must be explained in the pull
  request; re-record the reference only on purpose. Report results honestly,
  including failed checks.
- Biological parameters may be tuned for gameplay but must stay within the literature
  range. Every deviation goes into the "game scaling" table with source and reason.
- Score = seed mass, for human players and bots alike.
- Never trigger a score upload to `planted.ipk-gatersleben.de` from tests or bots.
- Do not add material imitating real people (the old "Sir David" narrator is being removed).
- User-facing text will be translated into English, German and Polish: keep strings
  out of logic code where possible.

## Known pitfalls
- The solver has a 1 s wall-clock limit (`server/dynamic_model.py`): under load,
  results depend on machine speed. Do not run many games in parallel for comparisons.
- Transfer-reaction coefficients are cached at module level (`server/helpers.py`):
  a second game in the same process behaves differently.
