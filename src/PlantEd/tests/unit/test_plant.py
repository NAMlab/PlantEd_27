"""Unit tests for the plant: organs, pools, transpiration (plan step 2.1).

Masses are in gram dry weight, pools in micromol, time in seconds.
"""
import random
from collections import namedtuple

import numpy as np
import pytest

from PlantEd import constants as c
from PlantEd.server.plant import Plant

Weather = namedtuple("state", ["temperature", "humidity", "precipitation"])


@pytest.fixture
def plant():
    return Plant(ground_grid_resolution=c.ROOT_GRID_SIZE, rng=random.Random(1))


# ------------------------------------------------------------------ start state
def test_start_masses(plant):
    assert plant.leaf_mass == c.START_LEAF_BIOMASS_GRAM
    assert plant.stem_mass == c.START_STEM_BIOMASS_GRAM
    assert plant.root_mass == c.START_ROOT_BIOMASS_GRAM
    assert plant.seeds == []
    assert plant.seed_mass == c.START_SEED_BIOMASS_GRAM  # the starting seed, not a flower
    assert plant.get_total_plant_mass() == pytest.approx(
        c.START_LEAF_BIOMASS_GRAM + c.START_STEM_BIOMASS_GRAM + c.START_ROOT_BIOMASS_GRAM
        + c.START_SEED_BIOMASS_GRAM)


def test_start_pools_are_full(plant):
    mass = plant.get_total_plant_mass()
    assert plant.max_starch_pool == pytest.approx(mass * c.MIMROMOL_STARCH_PER_GRAM_DRY_WEIGHT)
    assert plant.starch_pool == plant.max_starch_pool
    assert plant.max_water_pool == pytest.approx(mass * c.MAX_WATER_POOL_PER_GRAMM)
    assert plant.water_pool == plant.max_water_pool


def test_start_free_spots(plant):
    # The first branch has BRANCH_SPOTS_BASE spots; the first leaf uses one.
    assert plant.get_free_spots() == c.BRANCH_SPOTS_BASE - 1


# ------------------------------------------------------------------ new organs
@pytest.mark.parametrize("create, organs", [
    ("create_new_leaf", "leafs"), ("create_new_branch", "branches"), ("create_new_seed", "seeds")])
def test_new_organ_starts_empty_and_uses_a_spot(plant, create, organs):
    spots, count = plant.get_free_spots(), len(getattr(plant, organs))
    getattr(plant, create)()
    assert len(getattr(plant, organs)) == count + 1
    assert getattr(plant, organs)[-1].mass == 0
    # A new branch uses one spot but brings BRANCH_SPOTS_BASE spots of its own.
    gained = c.BRANCH_SPOTS_BASE if organs == "branches" else 0
    assert plant.get_free_spots() == spots - 1 + gained


def test_new_root(plant):
    plant.to_dict()  # sends and clears the ids of new roots
    plant.create_new_root((0.3, 1))  # a direction (x, y), as the client sends
    assert len(plant.roots) == 2 and plant.roots[1].mass == 0
    assert plant.new_root_ids == [1]
    plant.to_dict()
    assert plant.new_root_ids == []


def test_mass_to_grow(plant):
    assert plant.get_leaf_mass_to_grow() == pytest.approx(c.MAXIMUM_LEAF_BIOMASS_GRAM - plant.leaf_mass)
    assert plant.get_stem_mass_to_grow() == pytest.approx(c.MAXIMUM_STEM_BIOMASS_GRAM - plant.stem_mass)
    assert plant.get_root_mass_to_grow() == pytest.approx(c.MAXIMUM_ROOT_BIOMASS_GRAM - plant.root_mass)
    assert plant.get_seed_mass_to_grow() == 0  # no flowers yet
    plant.create_new_seed()
    assert plant.get_seed_mass_to_grow() == c.MAXIMUM_SEED_BIOMASS_GRAM


def test_root_grid(plant):
    grid = plant.get_root_grid()
    assert grid.shape == c.ROOT_GRID_SIZE
    assert grid.min() >= 0 and grid.max() <= 1
    assert grid.sum() > 0


# ------------------------------------------------------------------ growth and starch
def test_no_flux_no_change(plant):
    before = (plant.leaf_mass, plant.stem_mass, plant.root_mass, plant.seed_mass, plant.starch_pool)
    plant.update_masses(3600, 0, 0, 0, 0, 0, 0)
    assert (plant.leaf_mass, plant.stem_mass, plant.root_mass, plant.seed_mass, plant.starch_pool) == before


def test_growth_flux_is_per_gram_of_organ(plant):
    flux = 1e-6  # gram per gram organ and second
    leaf = plant.leaf_mass
    plant.update_masses(3600, 0, 0, flux, 0, 0, 0)
    assert plant.leaf_mass == pytest.approx(leaf * (1 + flux * 3600))


def test_starch_pool_is_capped_at_its_maximum(plant):
    plant.update_masses(3600, 0, 0, 0, 0, starch_out_flux=1.0, starch_in_flux=0)
    assert plant.starch_pool == plant.max_starch_pool


def test_available_starch_scales_with_the_slider(plant):
    full = plant.calc_available_starch_in_mol_per_gram_and_time(-100, 3600)
    assert full > 0
    assert plant.calc_available_starch_in_mol_per_gram_and_time(-50, 3600) == pytest.approx(full / 2)
    assert plant.calc_available_starch_in_mol_per_gram_and_time(0, 3600) == 0
    with pytest.raises(ValueError):
        plant.calc_available_starch_in_mol_per_gram_and_time(-100, 0)


@pytest.mark.xfail(strict=True, reason="Issue #40, found in step 2.1: the starch limit is divided by root mass, "
                   "but the model applies it per gram of stem (Starch_in_tx_stem), so the plant can use "
                   "stem/root times the intended share of its pool per step.")
def test_starch_used_per_step_is_the_intended_share(plant):
    plant.branches[0].mass = 2 * plant.root_mass  # stem twice as heavy as the roots
    dt = 3600
    bound = plant.calc_available_starch_in_mol_per_gram_and_time(-100, dt)
    pool = plant.starch_pool
    plant.update_masses(dt, 0, 0, 0, 0, 0, starch_in_flux=bound)  # the model uses the full bound
    intended = min(pool * c.PERCENT_OF_POOL_USABLE_PER_SIMULATION_STEP,
                   plant.max_starch_pool * c.PERCENT_OF_MAX_POOL_USABLE_PER_SIMULATION_STEP)
    assert pool - plant.starch_pool == pytest.approx(intended)


def test_available_water(plant):
    expected = min(plant.water_pool * c.PERCENT_OF_POOL_USABLE_PER_SIMULATION_STEP,
                   plant.max_water_pool * c.PERCENT_OF_MAX_POOL_USABLE_PER_SIMULATION_STEP) \
        / (plant.get_total_plant_mass() * 3600)
    assert plant.calc_available_water_in_mol_per_gram_and_time(3600) == pytest.approx(expected)


# ------------------------------------------------------------------ transpiration
def transpiration(plant, temperature=20, humidity=50, stomata=True, co2=1.0):
    plant.update_transpiration(co2, Weather(temperature, humidity, 0), stomata)
    return plant.get_transpiration_in_micromol_per_second_and_gram()


def test_no_transpiration_with_closed_stomata_or_no_co2_uptake(plant):
    assert transpiration(plant, stomata=False) == 0
    assert transpiration(plant, co2=0) == 0
    assert transpiration(plant, co2=-1) == 0


def test_transpiration_rises_with_heat_and_falls_with_humidity(plant):
    assert transpiration(plant, temperature=30) > transpiration(plant, temperature=10) > 0
    assert transpiration(plant, humidity=90) < transpiration(plant, humidity=30)


def test_transpiration_amount_is_per_gram_of_leaf(plant):
    rate = transpiration(plant)
    assert plant.get_transpiration_in_micromol(3600) == pytest.approx(rate * plant.leaf_mass * 3600)


def test_to_dict_has_what_the_client_reads(plant):
    keys = {"leafs_biomass", "stems_biomass", "roots_biomass", "seeds_biomass", "starch_pool",
            "max_starch_pool", "root", "water_pool", "max_water_pool", "open_spots"}
    assert keys <= set(plant.to_dict())
    assert np.isfinite(plant.to_dict()["starch_pool"])
