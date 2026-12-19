"""Mass balance at the organ maximum, transpiration below 0 °C, and rain at the cell
maximum (plan step 1.4, issues #6, #7, #9)."""
from collections import namedtuple

import numpy as np
import pytest

from PlantEd import constants as c
from PlantEd.grid import MetaboliteGrid
from PlantEd.server.plant import Branch, Leaf, Plant, Root, Seed, distribute_growth

ORGANS = [
    # (organ type, plant attribute, update method, maximum)
    ("leaf", "leafs", "update_leaf_mass", c.MAXIMUM_LEAF_BIOMASS_GRAM),
    ("stem", "branches", "update_stem_mass", c.MAXIMUM_STEM_BIOMASS_GRAM),
    ("root", "roots", "update_root_mass", c.MAXIMUM_ROOT_BIOMASS_GRAM),
    ("seed", "seeds", "update_seed_mass", c.MAXIMUM_SEED_BIOMASS_GRAM),
]
MAKE = {"leaf": lambda i, m: Leaf(i, m), "stem": lambda i, m: Branch(i, m, c.BRANCH_SPOTS_BASE),
        "root": lambda i, m: Root(i, m), "seed": lambda i, m: Seed(i, m)}


def plant_with(organ, attribute, masses):
    plant = Plant(ground_grid_resolution=(20, 6))
    setattr(plant, attribute, [MAKE[organ](i, m) for i, m in enumerate(masses)])
    return plant


# ------------------------------------------------------------------ mass balance (#6)
@pytest.mark.parametrize("organ, attribute, update, maximum", ORGANS)
def test_mass_is_conserved_when_an_organ_reaches_its_maximum(organ, attribute, update, maximum):
    # One organ is almost full, two are small: the full one's extra share must go to the others.
    masses = [maximum * 0.95, maximum * 0.1, maximum * 0.2]
    plant = plant_with(organ, attribute, masses)
    delta = maximum * 0.3
    getattr(plant, update)(delta)
    new = [o.mass for o in getattr(plant, attribute)]
    assert sum(new) - sum(masses) == pytest.approx(delta, rel=1e-12)
    assert plant.biomass_overflow[organ] == 0
    assert max(new) <= maximum
    assert new[0] == pytest.approx(maximum)


@pytest.mark.parametrize("organ, attribute, update, maximum", ORGANS)
def test_growth_beyond_all_maxima_is_counted_not_lost(organ, attribute, update, maximum):
    masses = [maximum * 0.9, maximum * 0.8]
    plant = plant_with(organ, attribute, masses)
    delta = maximum * 1.0  # more than the 0.3 * maximum of free space
    getattr(plant, update)(delta)
    new = [o.mass for o in getattr(plant, attribute)]
    assert new == pytest.approx([maximum, maximum])
    stored = sum(new) - sum(masses)
    assert stored + plant.biomass_overflow[organ] == pytest.approx(delta, rel=1e-12)


def test_growth_is_split_evenly_when_no_organ_is_full():
    organs = [Leaf(0, 0.01), Leaf(1, 0.02), Leaf(2, 0.03)]
    left = distribute_growth(organs, 0.03, max_mass=1.0)
    assert left == 0
    assert [o.mass for o in organs] == pytest.approx([0.02, 0.03, 0.04])


def test_flower_capacity_ignores_the_starting_seed():
    plant = plant_with("seed", "seeds", [0.5])
    assert plant.get_seed_mass_to_grow() == pytest.approx(c.MAXIMUM_SEED_BIOMASS_GRAM - 0.5)


# ------------------------------------------------------------------ frost (#7)
Weather = namedtuple("Weather", "temperature humidity precipitation")


def transpiration_at(temperature, humidity=60):
    plant = Plant(ground_grid_resolution=(20, 6))
    plant.update_transpiration(1.0, Weather(temperature, humidity, 0), stomata_open=True)
    return plant.transpiration


def test_transpiration_below_zero_is_small_positive_and_rises_with_temperature():
    temperatures = [-10, -6, -1, -0.5, 0, 0.5, 5, 20, 36.4, 40]
    values = [transpiration_at(t) for t in temperatures]
    assert all(v > 0 for v in values)
    assert values == sorted(values)  # warmer air -> more transpiration (same humidity)
    # Frost must not give more than mild weather (the old table gave the value of 37-39 °C).
    assert transpiration_at(-1) < transpiration_at(5)


def test_vapour_formula_matches_the_old_table_above_zero():
    old_table = {0: 0.269, 5: 0.378, 10: 0.522, 20: 0.961, 30: 1.687, 39: 2.703}
    for t, value in old_table.items():
        assert c.saturated_water_vapour_mol_per_m3(t) == pytest.approx(value, rel=0.005)


# ------------------------------------------------------------------ rain (#9)
def test_heavy_rain_does_not_fill_cells_above_their_maximum():
    grid = MetaboliteGrid(max_metabolite_cell=c.MAX_WATER_PER_CELL,
                          preset_fill_amount=c.MAX_WATER_PER_CELL / 2)
    for _ in range(48):
        grid.rain_like_increase(3600, rain=20)  # 20 mm/h, far above any level's weather
    assert grid.grid.max() <= c.MAX_WATER_PER_CELL
    assert np.all(grid.grid[:, 0] == c.MAX_WATER_PER_CELL)
