"""Files go to the user's data folder, never into the installed game (step 3.4, issue #26)."""
import json
from pathlib import Path

import pytest

from PlantEd import config, paths
from PlantEd.server import dynamic_model

PACKAGED_OPTIONS = Path(config.__file__).parent / "options.json"


@pytest.fixture(autouse=True)
def data_dir(tmp_path, monkeypatch):
    monkeypatch.setenv("PLANTED_DATA_DIR", str(tmp_path / "data"))
    return tmp_path / "data"


def test_packaged_options_hold_no_player_data():
    options = json.loads(PACKAGED_OPTIONS.read_text())
    assert options["name"] == "" and options["score"] == 0


def test_options_are_written_to_the_data_folder_only(data_dir):
    before = PACKAGED_OPTIONS.read_bytes()
    options = config.load_options()
    options["score"] = 3.5
    config.write_options(options)
    assert PACKAGED_OPTIONS.read_bytes() == before
    assert json.loads((data_dir / "options.json").read_text())["score"] == 3.5
    assert config.load_options()["score"] == 3.5


def test_first_start_gets_a_random_name_that_stays():
    first = config.load_options()["name"]
    assert first
    assert config.load_options()["name"] == first


def test_damaged_options_file_falls_back_to_defaults(data_dir):
    data_dir.mkdir(parents=True, exist_ok=True)
    (data_dir / "options.json").write_text("{not json")
    assert config.load_options()["music_volume"] == json.loads(PACKAGED_OPTIONS.read_text())["music_volume"]


def test_game_folders_are_new_and_inside_the_data_folder(data_dir):
    a = paths.new_game_dir("Dandy Grinner/../x")
    b = paths.new_game_dir("Dandy Grinner/../x")
    assert a != b
    assert a.parent == data_dir / "finished_games"
    assert ".." not in a.name and "/" not in a.name


def test_model_cache_gives_the_same_model(data_dir):
    dynamic_model.load_model.cache_clear()
    parsed = dynamic_model.load_model()  # reads the SBML file and writes the cache
    assert list((data_dir / "cache").glob("model_*.pickle"))
    dynamic_model.load_model.cache_clear()
    cached = dynamic_model.load_model()
    assert [r.id for r in cached.reactions] == [r.id for r in parsed.reactions]
    assert [(r.lower_bound, r.upper_bound) for r in cached.reactions] == \
        [(r.lower_bound, r.upper_bound) for r in parsed.reactions]
    assert [{m.id: c for m, c in r.metabolites.items()} for r in cached.reactions] == \
        [{m.id: c for m, c in r.metabolites.items()} for r in parsed.reactions]
    dynamic_model.load_model.cache_clear()


def test_damaged_model_cache_is_replaced(data_dir):
    dynamic_model.load_model.cache_clear()
    dynamic_model.load_model()
    cache = next((data_dir / "cache").glob("model_*.pickle"))
    cache.write_bytes(b"broken")
    dynamic_model.load_model.cache_clear()
    assert len(dynamic_model.load_model().reactions) > 3000
    dynamic_model.load_model.cache_clear()


@pytest.mark.parametrize("grams,text", [(0.05, "50 mg"), (0.0999, "100 mg"), (4.3054, "4.31 g"), (0.1, "0.10 g")])
def test_mass_is_shown_in_grams(grams, text):
    from PlantEd.client.ui import format_mass
    assert format_mass(grams) == text
