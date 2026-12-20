PlantEd

PlantEd is an engaging plant growth simulation game where players nurture a seedling into maturity. 
Strategically allocate biomass to develop leaves, branches, roots, and flowers, aiming to maximize seed mass by the end of the season. The plant starts on day 10 of its life and the season ends on day 35, so a game simulates 25 days. 
Navigate dynamic weather conditions, manage resources efficiently, and interact with fun elements like snails, bees, and mites. 
Challenge yourself to optimize growth strategies and achieve the highest scores. Immerse into the fascinating world of plant biology with PlantEd!

![grafik](https://github.com/NAMlab/PlantEd/assets/20724556/3555080f-9d2e-4953-81bb-710e50dd27a4)

![grafik](https://github.com/NAMlab/PlantEd/assets/20724556/42235acb-9960-41ba-ba5e-82ce1cd40a83)

[![DOI](https://zenodo.org/badge/388772914.svg)](https://zenodo.org/doi/10.5281/zenodo.10978201)

## Install and play

**Windows:** download `PlantEd-<version>-setup.exe` from the
[releases](https://github.com/NAMlab/PlantEd_27/releases), run it and start PlantEd from the
Start menu. It installs for your user only and needs no administrator rights. Windows may warn
about an unknown publisher ("Windows protected your PC"): choose "More info", then "Run anyway".
A zip (`PlantEd-<version>-windows.zip`) is there too: unpack it anywhere and start `PlantEd.exe`.

**From the source code** (Windows, Linux, macOS): the easiest way is [uv](https://docs.astral.sh/uv/getting-started/installation/), which also installs the right Python version (3.11) for you:

```
git clone https://github.com/NAMlab/PlantEd_27.git
cd PlantEd_27
uv run planted
```

The first start downloads Python and all packages, which takes a few minutes. Later starts are fast.

Without uv, use Python 3.11:

```
python -m venv .venv
.venv\Scripts\activate          # Windows; on Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt -e .
planted
```

`planted-server` starts only the simulation server (port 8765). `planted` starts its own server
on a free port, so two copies of the game on one computer do not disturb each other.

## Your files

PlantEd keeps your settings (`options.json`), a folder for each finished game (`finished_games/`)
and a cache of the plant model in one folder:

- Windows: `%LOCALAPPDATA%\PlantEd`
- macOS: `~/Library/Application Support/PlantEd`
- Linux: `~/.local/share/PlantEd`

Set `PLANTED_DATA_DIR` to use another folder. Nothing leaves your computer unless you press
"Upload score" at the end of a game.

## Build for Windows

```
uv run --group build python tools/build_windows.py
```

builds `dist/PlantEd/PlantEd.exe` and `dist/PlantEd-<version>-windows.zip` with PyInstaller
(`packaging/PlantEd.spec`) and checks that the built program loads a level and simulates.
The installer is made from that folder with Inno Setup (`packaging/installer.iss`). The GitHub
workflow "Windows build" does all of this; start it under Actions, or push a tag `v*`, and
download the files from the run's artifacts.

## Narrator

The narrator's texts are in `src/PlantEd/narration.json`; it shows them as text. A voice can
be added later, line by line, without code changes: see
`src/PlantEd/data/assets/narration/README.md`.

## Dependencies

Exact package versions are fixed in `uv.lock`. After changing dependencies in `pyproject.toml`, run `uv lock` and
`uv export --no-hashes --no-dev --no-emit-project -o requirements.txt`.
