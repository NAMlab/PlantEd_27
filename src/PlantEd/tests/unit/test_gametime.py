"""The game clock: pauses for several reasons and the player's speed (issue #16)."""
import pygame
import pytest

from PlantEd.client.utils import gametime as gt


@pytest.fixture
def clock(monkeypatch):
    now = {"ms": 1000}
    monkeypatch.setattr(pygame.time, "get_ticks", lambda: now["ms"])
    time = gt.GameTime.instance()
    time.reset()

    def advance(ms):
        now["ms"] += ms
    return time, advance


def test_normal_speed_runs(clock):
    time, advance = clock
    advance(1000)
    assert time.get_time() == 1000 * (gt.NORMAL_SPEED + 1)


def test_paused_clock_stands_still(clock):
    time, advance = clock
    time.pause()
    before = time.get_time()
    advance(5000)
    assert time.get_time() == before


def test_speed_chosen_during_automatic_pause_survives_it(clock):
    """Bug B2: the client paused while waiting for the server and restored the old speed."""
    time, advance = clock
    time.pause("server")
    time.fastest()
    assert time.GAMESPEED == gt.PAUSED_SPEED
    time.unpause("server")
    assert time.GAMESPEED == gt.FASTEST_SPEED


def test_player_pause_during_automatic_pause_ends_cleanly(clock):
    """Issue #16: pausing during an automatic pause left the game paused for good."""
    time, advance = clock
    time.pause("server")
    time.pause("player")
    time.unpause("server")
    assert time.paused  # the pause menu is still open
    time.unpause("player")
    assert not time.paused
    assert time.GAMESPEED == gt.NORMAL_SPEED


def test_automatic_pause_ending_does_not_end_player_pause(clock):
    time, advance = clock
    time.pause("player")
    time.pause("server")
    time.unpause("server")
    before = time.get_time()
    advance(1000)
    assert time.get_time() == before


def test_unpause_without_pause_keeps_speed(clock):
    time, advance = clock
    time.faster()
    time.unpause("connection")
    assert time.GAMESPEED == gt.FASTER_SPEED


def test_game_time_is_continuous_across_speed_changes(clock):
    time, advance = clock
    advance(1000)
    time.fastest()
    advance(1000)
    time.pause()
    advance(1000)
    time.unpause()
    advance(1000)
    expected = 1000 * (gt.NORMAL_SPEED + 1) + 2 * 1000 * (gt.FASTEST_SPEED + 1)
    assert time.get_time() == expected
