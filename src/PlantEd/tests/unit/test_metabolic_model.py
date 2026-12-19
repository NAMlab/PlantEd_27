"""Unit tests for the metabolic model and its link to plant and soil (plan step 2.1).

Fluxes are per gram of organ and second (micromol, or gram for biomass).
"""
import contextlib
import io

import pytest

from PlantEd.server import dynamic_model as dm
from PlantEd.server.simulation import Simulation


def message(leaf=33, stem=33, root=34, starch=0, stomata=True):
    return {"delta_t": 3600, "shop_actions": {},
            "growth_percentages": {"leaf_percent": leaf, "stem_percent": stem, "root_percent": root,
                                   "seed_percent": 0, "starch_percent": starch, "stomata": stomata}}


def simulation_at(hour, level="summer_low_nitrate"):
    """A new game, played with an even split until the given hour of day 1."""
    simulation = Simulation(level, seed=1)
    for _ in range(hour):
        step(simulation, message())
    return simulation


def step(simulation, msg):
    with contextlib.redirect_stdout(io.StringIO()):  # the model prints every step
        return simulation.step(msg)


def fluxes(simulation):
    return simulation.model.lp.last_result.fluxes


@pytest.fixture(scope="module")
def noon():
    return simulation_at(12)


# ------------------------------------------------------------------ the model file
def test_model_reactions(noon):
    model = noon.model
    assert len(model.lp.reaction_ids) > 3000
    for reaction in dm.READ_FLUXES:
        assert reaction in model.lp.col
    for pair, reactions in model.transfers.items():
        assert reactions, pair


# ------------------------------------------------------------------ one step
def test_daytime_step_is_optimal_and_grows(noon):
    before = noon.plant.leaf_mass, noon.plant.stem_mass, noon.plant.root_mass
    step(noon, message())
    assert noon.model.solver_status == "optimal"
    flux = fluxes(noon)
    assert flux[dm.PHOTON] > 0 and flux[dm.CO2] > 0
    assert (noon.plant.leaf_mass, noon.plant.stem_mass, noon.plant.root_mass) > before
    assert noon.plant.leaf_mass > before[0] and noon.plant.root_mass > before[2]


def test_growth_follows_the_sliders():
    simulation = simulation_at(12)
    step(simulation, message(leaf=20, stem=30, root=50))
    flux, plant = fluxes(simulation), simulation.plant
    # Each organ gets its share: flux * mass / percent is the same for all active organs.
    # Masses are taken after the step; the step changes them by far less than the tolerance.
    shares = [flux[dm.BIOMASS_LEAF] * plant.leaf_mass / 20, flux[dm.BIOMASS_STEM] * plant.stem_mass / 30,
              flux[dm.BIOMASS_ROOT] * plant.root_mass / 50]
    assert min(shares) > 0
    # Only to about 1 %: growth fluxes are near the solver tolerance (see flux_problem.py).
    assert max(shares) == pytest.approx(min(shares), rel=0.03)


def test_an_organ_at_zero_percent_does_not_grow():
    # The model itself; the game raises every organ to at least 0.1 % before calling it.
    simulation = simulation_at(12)
    stem = simulation.plant.stem_mass
    with contextlib.redirect_stdout(io.StringIO()):
        simulation.model.simulate(3600, message(leaf=50, stem=0, root=50)["growth_percentages"])
    assert fluxes(simulation)[dm.BIOMASS_LEAF] > 0
    assert fluxes(simulation)[dm.BIOMASS_STEM] == 0
    assert simulation.plant.stem_mass == stem


def test_the_game_keeps_every_organ_growing_a_little():
    simulation = simulation_at(12)
    step(simulation, message(leaf=50, stem=0, root=50))
    assert fluxes(simulation)[dm.BIOMASS_STEM] > 0  # 0 % is raised to 0.1 %


def test_no_light_no_photosynthesis():
    simulation = simulation_at(22)  # 22:00, dark
    step(simulation, message())
    assert simulation.model.get_bounds(dm.PHOTON) == (0, 0)
    assert fluxes(simulation)[dm.PHOTON] == 0
    assert fluxes(simulation)[dm.CO2] <= 0  # no CO2 fixation without light


def test_closed_stomata_take_up_no_co2():
    simulation = simulation_at(12)
    step(simulation, message(stomata=False))
    assert simulation.model.get_bounds(dm.CO2)[1] == 0
    assert fluxes(simulation)[dm.CO2] <= 0
    assert simulation.plant.transpiration == 0


def test_storing_starch_closes_starch_use():
    simulation = simulation_at(12)
    step(simulation, message(starch=30))
    assert simulation.model.get_bounds(dm.STARCH_IN) == (0, 0)
    assert fluxes(simulation)[dm.STARCH_OUT] > 0


def test_using_starch_at_night_lowers_the_pool():
    simulation = simulation_at(22)
    pool = simulation.plant.starch_pool
    step(simulation, message(starch=-100))
    assert simulation.model.get_bounds(dm.STARCH_IN)[1] > 0
    assert simulation.plant.starch_pool < pool


def test_transfer_coefficients_follow_organ_masses(noon, monkeypatch):
    model, plant = noon.model, noon.plant
    set_values = {}
    monkeypatch.setattr(model.lp, "set_coefficient",
                        lambda metabolite, reaction, value: set_values.__setitem__((metabolite, reaction), value))
    model.normalize_model()
    mass = {"root": plant.root_mass, "stem": plant.stem_mass, "leaf": plant.leaf_mass, "seed": plant.seed_mass}
    for (a, b), reactions in model.transfers.items():
        for reaction_id, metabolites in reactions:
            for metabolite_id, sign in metabolites:
                # A transfer from a to b: -mass_b on the metabolite in a, +mass_a on the one in b.
                assert set_values[(metabolite_id, reaction_id)] == (mass[a] if sign > 0 else -mass[b])


def test_water_taken_by_the_plant_leaves_the_soil():
    simulation = simulation_at(12)
    soil, pool = simulation.environment.water_grid.grid.sum(), simulation.plant.water_pool
    step(simulation, message())
    plant = simulation.plant
    taken_from_soil = soil - simulation.environment.water_grid.grid.sum()
    assert taken_from_soil > 0
    assert plant.water_pool <= plant.max_water_pool
