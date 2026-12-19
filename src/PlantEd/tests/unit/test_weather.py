"""Unit tests for the weather and the daylight curve (plan step 2.1).

The weather is a Markov chain learned from recorded hourly data per season; each level
has its own fixed seed. Temperature in °C, humidity in %, precipitation in mm per hour.
"""
from pathlib import Path

import pandas as pd
import pytest

from PlantEd import constants as c
from PlantEd.server.environment import Environment
from PlantEd.server.simulation import scenarios
from PlantEd.server.weather import WeatherSimulator

DATA = Path(c.__file__).parent


def data(level):
    return pd.read_csv(DATA / scenarios[level]["filename"])


@pytest.fixture(scope="module")
def summer():
    return data("summer_low_nitrate")


def test_same_seed_same_weather(summer):
    a, b = WeatherSimulator(summer, seed=7), WeatherSimulator(summer, seed=7)
    assert a.states == b.states


def test_other_seed_other_weather(summer):
    assert WeatherSimulator(summer, seed=7).states != WeatherSimulator(summer, seed=8).states


def test_weather_covers_more_than_a_game(summer):
    weather = WeatherSimulator(summer, seed=1)
    assert len(weather.states) > (c.GAME_DAYS + 1) * 24


@pytest.mark.parametrize("level", sorted(scenarios))
def test_weather_stays_in_the_range_of_its_data(level):
    df = data(level)
    weather = Environment(start_time=0, scenario=scenarios[level]).weather
    temperature = [s.temperature for s in weather.states]
    humidity = [s.humidity for s in weather.states]
    precipitation = [s.precipitation for s in weather.states]
    assert df["temp 2m avg"].min() <= min(temperature) and max(temperature) <= df["temp 2m avg"].max()
    assert 0 <= min(humidity) and max(humidity) <= 100
    assert 0 <= min(precipitation) and max(precipitation) <= df["precipitation"].max()


@pytest.mark.parametrize("level", sorted(scenarios))
def test_every_hour_of_a_game_has_weather(level):
    weather = Environment(start_time=0, scenario=scenarios[level]).weather
    for hour in range((c.GAME_DAYS + 1) * 24):
        assert weather.get_weather_state(hour) is weather.states[hour]


def test_levels_of_one_season_share_the_weather():
    low = Environment(0, scenarios["summer_low_nitrate"]).weather.states
    high = Environment(0, scenarios["summer_high_nitrate"]).weather.states
    assert low == high


# ------------------------------------------------------------------ daylight
@pytest.fixture(scope="module")
def environment():
    return Environment(start_time=0, scenario=scenarios["summer_low_nitrate"])


def light(environment, hour):
    return environment.get_sun_intensity_for_duration(hour * 3600, (hour + 1) * 3600)


def test_no_light_at_night(environment):
    for hour in list(range(0, 8)) + list(range(20, 24)):
        assert light(environment, hour) == 0
        assert light(environment, hour + 24 * 5) == 0  # the same every day


def test_light_peaks_in_the_early_afternoon_and_is_symmetric(environment):
    day = [light(environment, hour) for hour in range(8, 20)]
    assert max(day) == pytest.approx(light(environment, 13))
    assert day == pytest.approx(day[::-1])
    assert 0.98 < max(day) <= 1


def test_photons_scale_with_the_level_peak(environment):
    start, end = 13 * 3600, 14 * 3600
    assert environment.micromol_photon_per_square_meter(start, end) == pytest.approx(
        scenarios["summer_low_nitrate"]["photon_peak"] * light(environment, 13))
