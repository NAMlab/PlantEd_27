"""Scores screen: selecting a high score must not crash the game (found in the step 3.6
install test: FileNotFoundError './plots/118.PNG' after the score list was opened)."""
import os

import pandas as pd
import pygame
import pytest
import requests

from PlantEd.client.analysis import plot, scoring

CSV = "time,leaf_biomass,stem_biomass,root_biomass,seed_biomass\n0,1,1,1,0\n3600,2,1.5,1.2,0.1\n"


@pytest.fixture
def empty_cwd(tmp_path, monkeypatch):
    """Start the test in an empty folder, like a player starting the game anywhere."""
    monkeypatch.chdir(tmp_path)
    return tmp_path


def test_small_plot_is_drawn_in_memory(empty_cwd):
    pygame.init()
    df = pd.read_csv(__import__("io").StringIO(CSV))
    image = plot.generate_small_plot(df)
    assert isinstance(image, pygame.Surface)
    assert image.get_width() > 100 and image.get_height() > 100
    assert os.listdir(empty_cwd) == []  # no file or folder written next to the game


class FakeResponse:
    def __init__(self, text, status=200):
        self.text, self.status_code = text, status

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(f"{self.status_code}")


def test_get_csv_reads_the_log(monkeypatch):
    calls = []

    def fake_get(url, timeout=None, **kwargs):
        calls.append((url, timeout))
        return FakeResponse(CSV)
    monkeypatch.setattr(requests, "get", fake_get)
    df = scoring.get_csv(118)
    assert list(df.seed_biomass) == [0, 0.1]
    assert calls == [("https://planted.ipk-gatersleben.de/highscores/logs/118.csv", scoring.CSV_TIMEOUT_S)]


@pytest.mark.parametrize("failure", ["offline", "missing", "broken"])
def test_get_csv_gives_none_instead_of_crashing(monkeypatch, failure):
    def fake_get(url, timeout=None, **kwargs):
        if failure == "offline":
            raise requests.ConnectionError("no network")
        if failure == "missing":
            return FakeResponse("not found", 404)
        return FakeResponse("")  # empty file: pandas raises EmptyDataError (a ValueError)
    monkeypatch.setattr(requests, "get", fake_get)
    assert scoring.get_csv(118) is None


def test_unavailable_log_is_downloaded_once(monkeypatch):
    """A score without a log shows no plot and is not downloaded again every frame."""
    from PlantEd.client import game

    downloads = []
    monkeypatch.setattr(game.scoring, "get_csv", lambda id: downloads.append(id))
    scene = game.CustomScene.__new__(game.CustomScene)  # only the parts add_new_score uses
    scene.score_plot_list, scene.plot_dict = [], {}
    scene.selected_score, scene.selected_plot = None, object()
    selected = type("Score", (), {"id": 118})()
    scene.score_handler = type("List", (), {"get_selected": lambda self: selected})()
    for _ in range(5):  # five frames
        scene.update(0.03)
    assert downloads == [118]
    assert scene.selected_plot is None
