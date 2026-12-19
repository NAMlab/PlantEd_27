"""Unit tests for the soil: water and nitrate grids (plan step 2.1).

The grid has ROOT_GRID_SIZE cells (columns x depth rows, row 0 at the surface);
amounts are in micromol. The root grid gives, per cell, the share the roots reach (0..1).
"""
import numpy as np
import pytest

from PlantEd import constants as c
from PlantEd.grid import MetaboliteGrid
from PlantEd.server.environment import Environment
from PlantEd.server.simulation import scenarios


def water_grid(fill=1000.0):
    return MetaboliteGrid(max_metabolite_cell=c.MAX_WATER_PER_CELL, preset_fill_amount=fill)


def roots(cells):
    grid = np.zeros(c.ROOT_GRID_SIZE)
    for (x, y), share in cells.items():
        grid[x, y] = share
    return grid


# ------------------------------------------------------------------ filling
def test_rain_fills_only_the_top_row():
    grid = water_grid(0.0)
    grid.rain_like_increase(3600, rain=1.0)
    assert (grid.grid[:, 0] > 0).all()
    assert (grid.grid[:, 1:] == 0).all()


def test_no_rain_no_change():
    grid = water_grid()
    grid.rain_like_increase(3600, rain=0)
    assert (grid.grid == 1000).all()


def test_add2cell_is_capped_at_the_cell_maximum():
    grid = water_grid()
    grid.add2cell(500, 3, 2)
    assert grid.grid[3, 2] == 1500
    grid.add2cell(10 * c.MAX_WATER_PER_CELL, 3, 2)
    assert grid.grid[3, 2] == c.MAX_WATER_PER_CELL


# ------------------------------------------------------------------ trickle
def test_trickle_moves_water_down_without_creating_any():
    grid = water_grid(0.0)
    grid.grid[:, 0] = 5000
    before = grid.grid.sum()
    for _ in range(10):
        grid.trickle(360)
    assert grid.grid.min() >= 0
    assert grid.grid[:, 1].sum() > 0  # water reached the second row
    assert grid.grid.sum() <= before  # the bottom row drains away


def test_trickle_conserves_water_above_the_bottom_row():
    grid = water_grid(0.0)
    grid.grid[:, 0] = 5000
    grid.trickle(1)  # too short to reach the bottom row
    assert grid.grid.sum() == pytest.approx(20 * 5000)


# ------------------------------------------------------------------ what the roots reach
def test_available_absolute_is_the_share_the_roots_reach():
    grid = water_grid(1000.0)
    assert grid.available_absolute(roots({(0, 0): 1, (1, 0): 0.5})) == pytest.approx(1500)
    assert grid.available_absolute(np.zeros(c.ROOT_GRID_SIZE)) == 0


def test_uptake_limit_is_the_smaller_of_supply_and_michaelis_menten():
    grid = MetaboliteGrid(max_metabolite_cell=c.MAX_NITRATE_PER_CELL, preset_fill_amount=1.0)
    root_grid = roots({(0, 0): 1})
    rate = grid.available_relative_mm(3600, g_root=0.02, v_max=c.Vmax, k_m=c.Km, root_grid=root_grid)
    supply = 1.0 / (3600 * 0.02)
    michaelis_menten = c.Vmax * 1.0 / (c.Km + 1.0)
    assert rate == pytest.approx(min(supply, michaelis_menten))
    # Much nitrate: Michaelis-Menten saturates towards Vmax.
    grid.grid[:] = 1e6
    rate = grid.available_relative_mm(3600, 0.02, c.Vmax, c.Km, root_grid)
    assert rate == pytest.approx(c.Vmax, rel=1e-4)


# ------------------------------------------------------------------ drain
def test_drain_takes_exactly_the_amount_from_reached_cells():
    grid = water_grid(1000.0)
    root_grid = roots({(0, 0): 1, (1, 0): 1, (2, 1): 1})
    grid.drain(600, root_grid)
    assert grid.grid.sum() == pytest.approx(120 * 1000 - 600)
    assert grid.grid[5, 5] == 1000  # unreached cell untouched
    assert grid.grid.min() >= 0


def test_drain_empties_small_cells_first_and_takes_the_rest_evenly():
    grid = water_grid(1000.0)
    grid.grid[0, 0] = 10
    grid.drain(310, roots({(0, 0): 1, (1, 0): 1, (2, 0): 1}))
    assert grid.grid[0, 0] == 0
    assert grid.grid[1, 0] == pytest.approx(850) and grid.grid[2, 0] == pytest.approx(850)


def test_drain_nothing():
    grid = water_grid()
    grid.drain(0, roots({(0, 0): 1}))
    grid.drain(-5, roots({(0, 0): 1}))
    assert (grid.grid == 1000).all()


@pytest.mark.xfail(strict=True, reason="Issue #41, found in step 2.1: when more is asked than the roots reach, "
                   "drain() empties whole cells, also the part the roots do not reach (and divides "
                   "by zero on the way, which numpy turns into inf without an error).")
def test_drain_never_takes_more_than_the_roots_reach():
    grid = water_grid(100.0)
    root_grid = roots({(0, 0): 1, (1, 0): 0.5})
    reachable = grid.available_absolute(root_grid)  # 150
    before = grid.grid.sum()
    with np.errstate(divide="ignore", invalid="ignore"):
        grid.drain(1000, root_grid)
    assert before - grid.grid.sum() == pytest.approx(reachable)


def test_json_round_trip():
    grid = water_grid(123.0)
    grid.grid[4, 2] = 7
    assert MetaboliteGrid.from_json(grid.to_json()) == grid


# ------------------------------------------------------------------ environment
@pytest.mark.parametrize("level", sorted(scenarios))
def test_level_start_soil(level):
    env = Environment(start_time=0, scenario=scenarios[level])
    assert env.water_grid.grid.shape == c.ROOT_GRID_SIZE
    assert (env.water_grid.grid == c.MAX_WATER_PER_CELL / 20).all()
    expected = c.MAX_NITRATE_PER_CELL * scenarios[level]["nitrate_percent"] / 100
    assert env.nitrate_grid.grid[0, 0] == pytest.approx(expected)
    assert env.nitrate_grid.grid.max() <= c.MAX_NITRATE_PER_CELL


def test_watering_can_adds_its_amount_split_over_the_chosen_cells():
    env = Environment(start_time=0, scenario=scenarios["summer_low_nitrate"])
    before = env.water_grid.grid.copy()
    cells = [0.0] * 20
    for x in (3, 4, 5, 6):
        cells[x] = 0.25  # 7500 micromol each, below the cell maximum
    env.increase_water_grid({"cells": cells})
    added = env.water_grid.grid - before
    assert added.sum() == pytest.approx(c.WATERING_CAN_AMOUNT)
    assert added[3, 0] == pytest.approx(0.25 * c.WATERING_CAN_AMOUNT)
    assert added[:, 1:].sum() == 0


def test_watering_one_cell_overflows_at_the_cell_maximum():
    env = Environment(start_time=0, scenario=scenarios["summer_low_nitrate"])
    cells = [0.0] * 20
    cells[3] = 1.0  # 30000 micromol into one cell
    env.increase_water_grid({"cells": cells})
    assert env.water_grid.grid[3, 0] == c.MAX_WATER_PER_CELL


def test_fertiliser_adds_its_amount_to_the_chosen_cells():
    env = Environment(start_time=0, scenario=scenarios["summer_low_nitrate"])
    before = env.nitrate_grid.grid.copy()
    env.increase_nitrate_grid({"cells": [[2, 1, 0.1]]})
    added = env.nitrate_grid.grid - before
    assert added[2, 1] == pytest.approx(0.1 * c.NITRATE_FERTILIZE_AMOUNT)
    assert added.sum() == pytest.approx(added[2, 1])
