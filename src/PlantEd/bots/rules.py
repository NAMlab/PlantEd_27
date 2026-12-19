"""Rules that must always hold, checked at every step of a game (plan step 2.2).

Used by tests/rules/test_rules.py and by tools/bot_runs.py, so every bot game also
tests the game. See the test file for the list of rules and their tolerances.
"""
import contextlib
import io
import math
import random

from PlantEd import constants as c
from PlantEd.server import dynamic_model as dm
from PlantEd.server.simulation import Simulation

HOUR = 3600
ORGANS = {"leaf": dm.BIOMASS_LEAF, "stem": dm.BIOMASS_STEM, "root": dm.BIOMASS_ROOT, "seed": dm.BIOMASS_SEED}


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

    def play_bot(self, bot, max_hours=None):
        """Play with a bot (simulation -> message) until the game ends or max_hours."""
        return self.play(lambda simulation, hour, rng: bot(simulation),
                         max_hours if max_hours is not None else 10 ** 6)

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
            check("mass balance", math.isclose(gained, made, rel_tol=1e-6, abs_tol=1e-12), hour, (organ, gained, made))

        # Water: what leaves the soil fills the plant's pool or is used (taken up, transpired).
        # Water the model releases (negative uptake) is not returned to the soil; see the PR.
        s = self.soil
        left_soil = s["water"] - s["water_after"]
        into_plant = s["pool_after"] - s["pool"] + max(s["water_used"], 0)
        check("water balance", math.isclose(left_soil, into_plant, rel_tol=1e-6, abs_tol=1e-6), hour,
              (left_soil, into_plant))
        if s["nitrate_uptake"] > 0:
            check("nitrate balance", math.isclose(s["nitrate"] - s["nitrate_after"],
                s["nitrate_uptake"], rel_tol=1e-6, abs_tol=1e-12), hour)

        light = env.get_sun_intensity_for_duration(simulation.time - HOUR, simulation.time)
        # Up to 1e-9 is solver noise (seen: about 1e-11 in 4 of 90 bot games, step 2.3).
        check("no photosynthesis at night", light > 0 or abs(flux[dm.PHOTON]) <= 1e-9, hour, flux[dm.PHOTON])


def organ_masses(plant):
    return {"leaf": plant.leaf_mass, "stem": plant.stem_mass, "root": plant.root_mass, "seed": plant.seed_mass}


def summary(broken):
    rules = {}
    for rule, hour, details in broken:
        rules.setdefault(rule, []).append((hour, details))
    return {rule: f"{len(hits)} times, first at hour {hits[0][0]}: {hits[0][1]}" for rule, hits in rules.items()}
