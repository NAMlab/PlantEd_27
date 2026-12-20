"""The simulation runs without server, files or score upload (plan step 1.6)."""
import subprocess
import sys
from pathlib import Path

from PlantEd.server.simulation import Simulation, balanced_player, run_game


def test_core_imports_no_network_client_or_upload():
    # Run in a fresh interpreter so modules loaded by other tests do not count.
    code = ("import sys; import PlantEd.server.simulation; "
            "print(sorted(m for m in ('pygame', 'websockets', 'requests', 'PlantEd.client', "
            "'PlantEd.server.game', 'PlantEd.server.server') if m in sys.modules))")
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True)
    assert out.stdout.strip() == "[]"


def test_simulation_writes_no_files(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    simulation = Simulation("summer_low_nitrate", seed=1)
    for _ in range(3):
        state = simulation.step(balanced_player(simulation))
    assert state["running"] and state["gametime"] == 3 * 3600
    assert simulation.last_record["leaf_biomass"] == simulation.plant.leaf_mass
    assert list(tmp_path.iterdir()) == []


def test_simulation_cannot_upload(monkeypatch):
    import requests

    def no_network(*args, **kwargs):
        raise AssertionError("the simulation must not use the network")
    monkeypatch.setattr(requests, "post", no_network)
    monkeypatch.setattr(requests, "get", no_network)
    simulation = Simulation("summer_low_nitrate", seed=1)
    simulation.step(balanced_player(simulation))


def test_game_through_server_wrapper_equals_core(tmp_path, monkeypatch):
    from PlantEd.server.game import Game
    monkeypatch.chdir(tmp_path)
    game = Game("test", "cow", "summer_low_nitrate", seed=3)
    simulation = Simulation("summer_low_nitrate", seed=3)
    for _ in range(5):
        a = game.update(balanced_player(simulation))
        b = simulation.step(balanced_player(simulation))
        assert a == b
    game.log.close_model_file()
    log = [line for line in (Path(game.path_to_logs) / "model_logs.csv").read_text().splitlines() if line]
    assert len(log) == 1 + 5  # header and one row per update: the wrapper still logs


def test_full_game_in_one_call():
    def flowering_player(simulation):
        message = balanced_player(simulation)
        if simulation.time >= 48 * 3600 and simulation.plant.get_free_spots() > 0:
            message["shop_actions"] = {"buy_seed": 1}
        return message

    result = run_game("summer_low_nitrate", seed=1, player=flowering_player)
    # The end check runs before each step, so a game simulates one hour more than
    # GAME_DAYS (as before the split; noted in the pull request).
    assert result.hours == 25 * 24 + 1
    assert result.seed_mass > 0.011  # grew beyond the starting seed of 0.01 g
