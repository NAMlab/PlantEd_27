"""The narrator works without recordings and plays a recording when one is added (step 3.5)."""
import os
from types import SimpleNamespace

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame
import pytest

from PlantEd import config
from PlantEd.client.utils import narrator as narrator_module
from PlantEd.client.utils.narrator import (
    EVENT_LINES, MIN_READING_TIME, TIMED_LINES, Narrator, reading_time, voice_file)
from PlantEd.data.assets import data_dir


@pytest.fixture(scope="module", autouse=True)
def pygame_audio():
    pygame.init()
    pygame.mixer.init()
    pygame.display.set_mode((1, 1))
    yield
    pygame.quit()


def make_narrator(day=0):
    environment = SimpleNamespace(get_day_time=lambda: (day, 12, 0))
    organs = [SimpleNamespace(leaves=[1]), SimpleNamespace(curve=SimpleNamespace(branches=[1])),
              SimpleNamespace(root_drawer=None), SimpleNamespace(flowers=[])]
    plant = SimpleNamespace(organs=organs, water_pool=1)   # no event line is due
    return Narrator(pos=(10, 800), environment=environment, plant=plant, img_size=(70, 70), width=650)


def test_no_material_of_the_old_narrator_is_left():
    assets = data_dir / "assets"
    assert not (assets / "attenborough").exists()
    assert not (assets / "sir_david.jpeg").exists()


def test_every_triggered_line_has_a_text():
    tags = {str(entry["tag"]) for entry in config.load_narration()}
    assert {tag for tag, _ in TIMED_LINES} <= tags
    assert EVENT_LINES <= tags


def test_voice_file_is_optional(tmp_path):
    assert voice_file("0", "en", tmp_path) is None
    (tmp_path / "de").mkdir()
    (tmp_path / "de" / "bloom.ogg").write_bytes(b"")
    assert voice_file("bloom", "de", tmp_path) == tmp_path / "de" / "bloom.ogg"
    assert voice_file("bloom", "en", tmp_path) is None


def test_reading_time_grows_with_the_text():
    assert reading_time(["short"]) == MIN_READING_TIME
    assert reading_time(["word " * 50]) == pytest.approx(20)


def test_text_only_line_is_shown_then_hidden_and_the_next_follows():
    narrator = make_narrator(day=0)
    first = narrator.voiceboxes[0]
    assert first.voiceline is None

    narrator.update(0.05)                      # day 0: the first timed line is queued
    narrator.update(0.05)                      # ... and shown
    assert narrator.active_voicebox is first and not first.hide
    narrator.queue_voicebox(narrator.voiceboxes[1])

    narrator.pause()
    narrator.update(first.show_time() + 1)     # paused: the text stays
    assert not first.hide
    narrator.unpause()

    narrator.update(first.show_time() - 0.2)
    assert narrator.active_voicebox is first and not first.hide
    narrator.update(0.5)                       # time is up: hidden, next line starts
    assert first.hide
    assert narrator.active_voicebox is narrator.voiceboxes[1]


def test_recording_is_played_when_present(tmp_path, monkeypatch):
    (tmp_path / "en").mkdir()
    sound = pygame.mixer.Sound(buffer=bytes(44100 * 4 * 20))   # 20 s of silence
    path = tmp_path / "en" / "0.wav"
    path.write_bytes(b"")
    monkeypatch.setattr(narrator_module, "VOICE_DIR", tmp_path)
    monkeypatch.setattr(narrator_module.AssetHandler.instance(), "sfx", lambda p, volume=None: sound)

    narrator = make_narrator(day=0)
    first = narrator.voiceboxes[0]
    assert first.voiceline is sound
    assert all(box.voiceline is None for box in narrator.voiceboxes[1:])
    assert first.show_time() >= sound.get_length() > first.reading_time
