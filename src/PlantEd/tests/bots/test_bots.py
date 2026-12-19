"""Scripted bots (plan step 2.3): valid moves on every level, the rules hold, reproducible.

Full games of all bots on all levels: tools/bot_runs.py (tests/reference/bots/).
"""
import contextlib
import io
import subprocess
import sys

import pytest

from PlantEd import constants as c
from PlantEd.bots import BOTS, run_bot
from PlantEd.bots.rules import CheckedGame, summary
from PlantEd.server.simulation import Simulation, scenarios

SLIDERS = ("leaf_percent", "stem_percent", "root_percent", "seed_percent", "starch_percent", "stomata")
SHOP = {"buy_leaf", "buy_branch", "buy_root", "buy_seed", "buy_watering_can", "buy_nitrate"}


def check_message(msg):
    assert msg["delta_t"] == c.SIMULATION_STEP_SECONDS
    sliders = msg["growth_percentages"]
    assert set(sliders) == set(SLIDERS)
    for name in ("leaf_percent", "stem_percent", "root_percent"):
        assert 0 <= sliders[name] <= 100
    assert -100 <= sliders["starch_percent"] <= 100
    assert isinstance(sliders["stomata"], bool)
    assert set(msg["shop_actions"]) <= SHOP
    for action, content in msg["shop_actions"].items():
        if action in ("buy_leaf", "buy_branch", "buy_seed"):
            assert isinstance(content, int) and content >= 0
        elif action == "buy_root":
            assert all(len(direction) == 2 for direction in content["directions"])
        elif action == "buy_watering_can":
            assert len(content["cells"]) == c.ROOT_GRID_SIZE[0] and sum(content["cells"]) == pytest.approx(1)
        else:
            assert all(0 <= x < c.ROOT_GRID_SIZE[0] and 0 <= y < c.ROOT_GRID_SIZE[1] and share > 0
                       for x, y, share in content["cells"])


@pytest.mark.parametrize("level", sorted(scenarios))
@pytest.mark.parametrize("bot_name", sorted(BOTS))
def test_bot_plays_valid_moves_and_the_rules_hold(bot_name, level):
    bot = BOTS[bot_name](seed=1)
    seen = []

    def checked(simulation):
        msg = bot(simulation)
        check_message(msg)
        seen.append(msg)
        return msg

    game = CheckedGame(level, seed=1)
    with contextlib.redirect_stdout(io.StringIO()):
        game.play_bot(checked, max_hours=36)
    assert len(seen) == 36
    assert summary(game.broken) == {}
    assert game.simulation.green_thumbs >= 0


def test_same_seed_same_decisions():
    def decisions(seed):
        bot, simulation, out = BOTS["random"](seed=seed), Simulation("spring_low_nitrate", seed=seed), []
        with contextlib.redirect_stdout(io.StringIO()):
            for _ in range(24):
                msg = bot(simulation)
                out.append(msg)
                simulation.step(msg)
        return out
    assert decisions(4) == decisions(4)
    assert decisions(4) != decisions(5)


def message_at(bot_name, day, hour):
    simulation = Simulation("summer_low_nitrate", seed=1)
    simulation.time = (day * 24 + hour) * 3600  # only what the bot reads; nothing is simulated
    return BOTS[bot_name](seed=1)(simulation)


def test_nature_like_life_history():
    rosette = message_at("nature_like", 2, 12)["growth_percentages"]
    bolting = message_at("nature_like", 12, 12)["growth_percentages"]
    assert rosette["leaf_percent"] > rosette["stem_percent"] and rosette["root_percent"] > rosette["stem_percent"]
    assert bolting["stem_percent"] > bolting["leaf_percent"]
    flowering = message_at("nature_like", 16, 12)
    assert flowering["shop_actions"].get("buy_seed", 0) > 0  # all free spots
    for msg in (message_at("nature_like", 5, 12), message_at("nature_like", 5, 23)):
        assert "buy_watering_can" not in msg["shop_actions"] and "buy_nitrate" not in msg["shop_actions"]


def test_nature_like_day_and_night():
    day, night = message_at("nature_like", 5, 12)["growth_percentages"], \
        message_at("nature_like", 5, 23)["growth_percentages"]
    assert day["stomata"] and day["starch_percent"] > 0  # stores starch by day
    assert not night["stomata"] and night["starch_percent"] < 0  # uses it at night


def test_flowers_only_buys_flowers_at_once():
    assert message_at("flowers_only", 0, 0)["shop_actions"]["buy_seed"] > 0


def test_full_game_with_a_bot():
    with contextlib.redirect_stdout(io.StringIO()):
        result = run_bot("nature_like", "summer_low_nitrate", seed=1)
    assert result.hours == c.GAME_DAYS * 24 + 1
    assert result.seed_mass > c.START_SEED_BIOMASS_GRAM  # it made seeds


def test_bots_import_no_network_client_or_upload():
    code = ("import sys; import PlantEd.bots; "
            "print(sorted(m for m in ('pygame', 'websockets', 'requests', 'PlantEd.client', "
            "'PlantEd.server.game', 'PlantEd.server.server') if m in sys.modules))")
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True)
    assert out.stdout.strip() == "[]"
