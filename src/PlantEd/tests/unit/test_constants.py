"""One source for the values the client and the server share (plan step 1.5, issue #15)."""
import ast
import inspect
import json
from pathlib import Path

from PlantEd import constants as c
from PlantEd.server.game import Game
from PlantEd.server.simulation import Simulation

PACKAGE = Path(c.__file__).parent


def top_level_names(path):
    tree = ast.parse(path.read_text(encoding="utf-8"))
    names = set()
    for node in tree.body:
        targets = node.targets if isinstance(node, ast.Assign) else \
            [node.target] if isinstance(node, ast.AnnAssign) else []
        names.update(t.id for t in targets if isinstance(t, ast.Name))
    return names


def test_config_does_not_redefine_constants():
    # The season used to be 35 days in config.py and 25 in constants.py, and the watering
    # can amount was defined in both with different meanings.
    shared = top_level_names(PACKAGE / "config.py") & top_level_names(PACKAGE / "constants.py")
    assert shared == set()


def test_season_days():
    assert c.LAST_DAY == c.START_DAY + c.GAME_DAYS
    assert (c.START_DAY, c.GAME_DAYS, c.LAST_DAY) == (10, 25, 35)


def test_server_defaults_come_from_constants():
    for cls in (Game, Simulation):
        defaults = inspect.signature(cls.__init__).parameters
        assert defaults["resolution"].default == c.SIMULATION_STEP_SECONDS
        assert defaults["green_thumbs"].default == c.START_GREEN_THUMBS


def test_server_game_ends_after_game_days():
    game = Simulation.__new__(Simulation)  # only the end check, without a plant and model
    game.running = True
    game.time = c.GAME_DAYS * 24 * 3600 - 1
    game.check_game_end()
    assert game.running
    game.time += 1
    game.check_game_end()
    assert not game.running


def test_client_defaults_come_from_constants():
    from PlantEd.client.gameobjects.plant import Plant as ClientPlant
    assert inspect.signature(ClientPlant.__init__).parameters["upgrade_points"].default == \
        c.START_GREEN_THUMBS


def test_tutorial_names_the_last_day():
    lines = [line for box in json.loads((PACKAGE / "infoboxes.json").read_text(encoding="utf-8"))["boxes"]
             for line in box["lines"]]
    day_lines = [line for line in lines if "Day" in line and any(ch.isdigit() for ch in line)]
    assert day_lines and all(f"Day {c.LAST_DAY}" in line for line in day_lines)
