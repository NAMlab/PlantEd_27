"""Games in one process must not influence each other (plan step 1.3, issue #4).

A game with the same seed and the same player inputs must give the same result,
whatever ran before it in the process and whatever other code did with the
global random generators.
"""
import contextlib
import io
import random
import warnings

import numpy as np
import pytest

HOURS = 36


def player_input(hour):
    """Fixed inputs that also buy a root and a leaf, so random root shapes are used."""
    shop = dict(buy_watering_can=None, buy_nitrate=None, buy_leaf=None,
                buy_branch=None, buy_root=None, buy_seed=None)
    if hour == 10:
        shop["buy_root"] = {"directions": [[0.3, 1]]}
    if hour == 20:
        shop["buy_leaf"] = 1
    night = not 8 <= hour % 24 < 20
    return dict(delta_t=3600,
                growth_percentages=dict(leaf_percent=40, stem_percent=30, root_percent=30,
                                        seed_percent=0, starch_percent=-50 if night else 20,
                                        stomata=not night),
                shop_actions=shop)


def play(level, seed, tmp_path, monkeypatch):
    from PlantEd.server.game import Game

    tmp_path.mkdir(parents=True, exist_ok=True)
    monkeypatch.chdir(tmp_path)  # the game writes its logs to ./data
    with warnings.catch_warnings(), contextlib.redirect_stdout(io.StringIO()):
        warnings.simplefilter("ignore")
        game = Game("test", "cow", level, seed=seed)
        rows = []
        for hour in range(HOURS):
            state = game.update(player_input(hour))
            p = game.plant
            rows.append((p.leaf_mass, p.stem_mass, p.root_mass, p.seed_mass, p.starch_pool,
                         p.water_pool, state["water_available"], state["nitrate_available"],
                         len(p.roots), len(p.leafs)))
        game.log.model_file.close()
    return rows


def scramble_global_random(k):
    random.seed(1000 + k)
    np.random.seed(k)
    for _ in range(k):
        random.random()


def test_three_games_in_one_process_are_identical(tmp_path, monkeypatch):
    results = []
    for k in range(3):
        scramble_global_random(k)
        results.append(play("summer_low_nitrate", 42, tmp_path / str(k), monkeypatch))
    assert results[0] == results[1] == results[2]


def test_other_level_in_between_changes_nothing(tmp_path, monkeypatch):
    first = play("fall_high_nitrate", 7, tmp_path / "a", monkeypatch)
    play("spring_low_nitrate", 3, tmp_path / "b", monkeypatch)
    again = play("fall_high_nitrate", 7, tmp_path / "c", monkeypatch)
    assert first == again


@pytest.mark.parametrize("level", ["summer_low_nitrate"])
def test_seed_controls_root_shape(level, tmp_path, monkeypatch):
    """Different seeds give different root shapes; this documents where randomness enters."""
    from PlantEd.server.game import Game

    monkeypatch.chdir(tmp_path)
    with contextlib.redirect_stdout(io.StringIO()):
        grids = [Game("test", "cow", level, seed=s).plant.root_generator.root_grids[0] for s in (1, 2, 1)]
    assert np.array_equal(grids[0], grids[2])
    assert not np.array_equal(grids[0], grids[1])
