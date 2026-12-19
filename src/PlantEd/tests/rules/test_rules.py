"""Rules that must always hold, checked at every step of whole games (plan step 2.2).

- no negative masses, pools or soil, and nothing above its maximum;
- organs never shrink;
- mass balance: what the organs gain is what the model's biomass fluxes made;
- water and nitrate balance: what leaves the soil is what the plant takes up;
- no photosynthesis at night, no growth without light, starch, nitrate, water or CO2;
- the same seed and inputs give the same game.

Games are played with simple players (idle, balanced, flowers, random) on all levels.
"""

import pytest

from PlantEd import constants as c
from PlantEd.bots.rules import HOUR, CheckedGame, organ_masses, summary
from PlantEd.server.simulation import scenarios

FULL_GAME = c.GAME_DAYS * 24 + 1  # the game simulates one hour more (see simulation.py)


# ------------------------------------------------------------------ players
def message(leaf=33, stem=33, root=34, starch=0, stomata=True, shop=None):
    return {"delta_t": HOUR, "shop_actions": shop or {},
            "growth_percentages": {"leaf_percent": leaf, "stem_percent": stem, "root_percent": root,
                                   "seed_percent": 0, "starch_percent": starch, "stomata": stomata}}


def idle(simulation, hour, rng):
    return message()


def balanced(simulation, hour, rng):
    night = hour % 24 < 8 or hour % 24 >= 20
    shop = {}
    if hour % 24 == 10 and simulation.plant.get_free_spots() > 0:
        shop["buy_leaf"] = 1
    if hour % 48 == 11:
        shop["buy_watering_can"] = {"cells": [0.0] * 8 + [0.5, 0.5] + [0.0] * 10}
    return message(starch=-100 if night else 20, shop=shop)


def flowers(simulation, hour, rng):
    shop = {"buy_seed": 1} if hour > 48 and simulation.plant.get_free_spots() > 0 else {}
    return message(starch=-50 if hour % 24 < 8 else 10, shop=shop)


def random_player(simulation, hour, rng):
    weights = [rng.random() for _ in range(3)]
    total = sum(weights)
    x, shop = rng.random(), {}
    if x < 0.05:
        shop["buy_leaf"] = 1
    elif x < 0.10:
        shop["buy_branch"] = 1
    elif x < 0.13:
        shop["buy_root"] = {"directions": [(rng.uniform(-1, 1), 1)]}
    elif x < 0.16:
        shop["buy_seed"] = 1
    elif x < 0.20:
        shop["buy_watering_can"] = {"cells": [1 / 20] * 20}
    elif x < 0.24:
        shop["buy_nitrate"] = {"cells": [[rng.randrange(20), 0, 0.5]]}
    return message(*[100 * w / total for w in weights], starch=rng.uniform(-100, 100),
                   stomata=rng.random() < 0.7, shop=shop)


# ------------------------------------------------------------------ whole games
GAMES = [("summer_low_nitrate", player, FULL_GAME) for player in (idle, balanced, flowers, random_player)] + \
        [(level, random_player, 7 * 24) for level in sorted(scenarios) if level != "summer_low_nitrate"]


@pytest.mark.parametrize("level, player, hours", GAMES, ids=[f"{g[0]}-{g[1].__name__}" for g in GAMES])
def test_rules_hold_in_a_whole_game(level, player, hours):
    game = CheckedGame(level)
    states = game.play(player, hours)
    assert len(states) == hours
    assert summary(game.broken) == {}


def test_same_seed_same_game():
    first = CheckedGame("spring_low_nitrate", seed=5).play(random_player, 72, seed=5)
    second = CheckedGame("spring_low_nitrate", seed=5).play(random_player, 72, seed=5)
    assert first == second


def test_other_seed_other_game():
    first = CheckedGame("spring_low_nitrate", seed=5).play(idle, 24)
    second = CheckedGame("spring_low_nitrate", seed=6).play(idle, 24)
    assert first != second  # the starting root differs (CLAUDE.md, issue #35)


# ------------------------------------------------------------------ no growth without resources
def game_at(hour, level="summer_high_nitrate"):
    game = CheckedGame(level)
    game.play(idle, hour)
    return game


def growth(game, msg, hours=1):
    plant = game.simulation.plant
    before = sum(organ_masses(plant).values())
    game.play(lambda simulation, hour, rng: msg, hours)
    return sum(organ_masses(plant).values()) - before


NOISE = 1e-10  # gram; solver noise is about 1e-12 per step


def test_no_growth_at_night_without_starch():
    assert growth(game_at(22), message(starch=50)) < NOISE  # storing starch: none is used
    game = game_at(22)
    game.simulation.plant.starch_pool = 0
    assert growth(game, message(starch=-100)) < NOISE  # using starch, but the pool is empty


def test_starch_lets_the_plant_grow_at_night():
    assert growth(game_at(22), message(starch=-100)) > 1e-4


def test_no_growth_without_nitrate():
    game = game_at(11)
    game.simulation.environment.nitrate_grid.grid[:] = 0
    assert growth(game, message(), hours=3) < NOISE


def test_no_growth_without_water():
    game = game_at(11)
    simulation = game.simulation
    simulation.environment.water_grid.grid[:] = 0
    simulation.plant.water_pool = 0
    weather = simulation.environment.weather
    weather.states = [state._replace(precipitation=0) for state in weather.states]  # and no rain
    assert growth(game, message(), hours=3) < NOISE


def test_no_growth_with_closed_stomata_in_daylight_and_no_starch():
    assert growth(game_at(11), message(stomata=False), hours=3) < NOISE


def test_daylight_growth_for_comparison():
    assert growth(game_at(11), message(), hours=3) > 1e-3
