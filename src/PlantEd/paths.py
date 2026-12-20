"""Where PlantEd writes files: one folder per user, never inside the installed game.

- Windows: %LOCALAPPDATA%\\PlantEd
- macOS:   ~/Library/Application Support/PlantEd
- Linux:   $XDG_DATA_HOME/PlantEd or ~/.local/share/PlantEd
- PLANTED_DATA_DIR overrides all of these (tests, play-through runs).

Inside: options.json (the player's settings), finished_games/ (one folder per game,
shared by client and server) and cache/ (the parsed metabolic model).
"""
import os
import re
import sys
import time
from pathlib import Path


def data_dir() -> Path:
    override = os.environ.get("PLANTED_DATA_DIR")
    if override:
        base = Path(override)
    elif sys.platform == "win32":
        base = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local")) / "PlantEd"
    elif sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support" / "PlantEd"
    else:
        base = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share")) / "PlantEd"
    base.mkdir(parents=True, exist_ok=True)
    return base


def options_file() -> Path:
    return data_dir() / "options.json"


def cache_dir() -> Path:
    path = data_dir() / "cache"
    path.mkdir(exist_ok=True)
    return path


def new_game_dir(player_name: str) -> Path:
    """A new, empty folder for one game's files."""
    safe_name = re.sub(r"[^A-Za-z0-9_-]+", "_", player_name).strip("_") or "player"
    stamp = time.strftime("%Y-%m-%d_%H-%M-%S")
    games = data_dir() / "finished_games"
    games.mkdir(parents=True, exist_ok=True)
    for number in range(1, 1000):  # two games in the same second get their own folders
        path = games / f"{safe_name}_{stamp}_{number}"
        try:
            path.mkdir()
            return path
        except FileExistsError:
            continue
    raise RuntimeError(f"no free game folder in {games}")
