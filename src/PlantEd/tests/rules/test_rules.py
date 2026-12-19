"""Rules that must always hold, checked at every step of whole games (plan step 2.2).

- no negative masses, pools or soil, and nothing above its maximum;
- organs never shrink;
- mass balance: what the organs gain is what the model's biomass fluxes made;
- water and nitrate balance: what leaves the soil is what the plant takes up;
- no photosynthesis at night, no growth without light, starch, nitrate, water or CO2;
- the same seed and inputs give the same game.

Games are played with simple players (idle, balanced, flowers, random) on all levels.
"""
import contextlib
import io
import random

import pytest

from PlantEd import constants as c
from PlantEd.server import dynamic_model as dm
from PlantEd.server.simulation import Simulation, scenarios

HOUR = 3600
FULL_GAME = c.GAME_DAYS * 24 + 1  # the game simulates one hour more (see simulation.py)
ORGANS = {"leaf": dm.BIOMASS_LEAF, "stem": dm.BIOMASS_STEM, "root": dm.BIOMASS_ROOT, "seed": dm.BIOMASS_SEED}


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


# ------------------------------------------------------------------ checked game
class CheckedGame:
    """Plays a game and records every broken rule as (rule, hour, details)."""

    def __init__(self, level, seed=1):
        self.simulation = Simulation(level, seed=seed)
        self.broken = []
        self.soil = {}
        model = self.simulation.model
        original = model.update_environment

        def update_environment(delta_t, water_per_second, nitrate_per_second):
            # Soil and plant water just around the model's uptake.
            env, plant = self.simulation.environment, self.simulation.plant
            self.soil = dict(water=env.water_grid.grid.sum(), nitrate=env.nitrate_grid.grid.sum(),
                             pool=plant.water_pool, nitrate_uptake=nitrate_per_second * delta_t,
                             water_used=water_per_second * delta_t + plant.get_transpiration_in_micromol(delta_t))
            original(delta_t, water_per_second, nitrate_per_second)
            self.soil.update(water_after=env.water_grid.grid.sum(), nitrate_after=env.nitrate_grid.grid.sum(),
                             pool_after=plant.water_pool)

        model.update_environment = update_environment

    def check(self, rule, ok, hour, details=None):
        if not ok:
            self.broken.append((rule, hour, details))

    def play(self, player, hours, seed=1):
        rng = random.Random(seed)
        simulation, plant = self.simulation, self.simulation.plant
        states = []
        for hour in range(hours):
            masses = organ_masses(plant)
            overflow = dict(plant.biomass_overflow)
            with contextlib.redirect_stdout(io.StringIO()):  # the model prints every step
                state = simulation.step(player(simulation, hour, rng))
            if not state:
                break
            states.append(state)
            self.check_step(hour, masses, overflow)
        return states

    def check_step(self, hour, masses, overflow):
        simulation, plant = self.simulation, self.simulation.plant
        env, check = simulation.environment, self.check
        after = organ_masses(plant)

        for organ in ORGANS:
            check("no negative mass", after[organ] >= 0, hour, organ)
            check("organs never shrink", after[organ] >= masses[organ], hour, organ)
        check("no negative starch", plant.starch_pool >= -1e-12, hour, plant.starch_pool)
        check("no negative plant water", plant.water_pool >= -1e-9, hour, plant.water_pool)
        check("starch within its maximum", plant.starch_pool <= plant.max_starch_pool * (1 + 1e-9), hour)
        check("plant water within its maximum", plant.water_pool <= plant.max_water_pool * (1 + 1e-9), hour)
        for name, grid, maximum in (("water", env.water_grid.grid, c.MAX_WATER_PER_CELL),
                                    ("nitrate", env.nitrate_grid.grid, c.MAX_NITRATE_PER_CELL)):
            check(f"no negative soil {name}", grid.min() >= -1e-9, hour, grid.min())
            check(f"soil {name} within the cell maximum", grid.max() <= maximum + 1e-9, hour, grid.max())
        check("no negative green thumbs", simulation.green_thumbs >= 0, hour)

        flux = simulation.model.lp.last_result.fluxes
        # Mass balance per organ type: gain (plus what fit no organ) = flux * mass * dt.
        # Fluxes of about -1e-12 (solver noise) do not shrink organs, hence max(flux, 0).
        for organ, reaction in ORGANS.items():
            made = max(flux[reaction], 0) * masses[organ] * HOUR
            gained = after[organ] - masses[organ] + plant.biomass_overflow[organ] - overflow[organ]
            check("mass balance", gained == pytest.approx(made, rel=1e-6, abs=1e-12), hour, (organ, gained, made))

        # Water: what leaves the soil fills the plant's pool or is used (taken up, transpired).
        # Water the model releases (negative uptake) is not returned to the soil; see the PR.
        s = self.soil
        left_soil = s["water"] - s["water_after"]
        into_plant = s["pool_after"] - s["pool"] + max(s["water_used"], 0)
        check("water balance", left_soil == pytest.approx(into_plant, rel=1e-6, abs=1e-6), hour,
              (left_soil, into_plant))
        if s["nitrate_uptake"] > 0:
            check("nitrate balance", s["nitrate"] - s["nitrate_after"] == pytest.approx(
                s["nitrate_uptake"], rel=1e-6, abs=1e-12), hour)

        light = env.get_sun_intensity_for_duration(simulation.time - HOUR, simulation.time)
        check("no photosynthesis at night", light > 0 or flux[dm.PHOTON] == 0, hour, flux[dm.PHOTON])


def organ_masses(plant):
    return {"leaf": plant.leaf_mass, "stem": plant.stem_mass, "root": plant.root_mass, "seed": plant.seed_mass}


def summary(broken):
    rules = {}
    for rule, hour, details in broken:
        rules.setdefault(rule, []).append((hour, details))
    return {rule: f"{len(hits)} times, first at hour {hits[0][0]}: {hits[0][1]}" for rule, hits in rules.items()}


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
