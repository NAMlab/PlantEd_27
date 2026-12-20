"""A game played through the websocket server: the simulation plus a log file and the
score upload. The simulation itself is in `simulation.py` and needs neither."""
import logging
import os
import time

from PlantEd.client.analysis import scoring
from PlantEd.client.analysis.logger import Log
from PlantEd.constants import SIMULATION_STEP_SECONDS, START_GREEN_THUMBS
from PlantEd.server.simulation import Simulation, scenarios  # noqa: F401 (scenarios: old import path)

logger = logging.getLogger("server")
logging.basicConfig(level=logging.ERROR)


class Game:
    def __init__(self, player_name, icon_name, level_name="spring_high_nitrate", start_time=0,
                 resolution=SIMULATION_STEP_SECONDS, green_thumbs=START_GREEN_THUMBS, seed=None):
        self.simulation = Simulation(level_name=level_name, seed=seed, start_time=start_time,
                                     resolution=resolution, green_thumbs=green_thumbs)
        since_epoch = time.time()
        self.path_to_logs = "./data/finished_games/{}{}".format(player_name, since_epoch)
        os.makedirs(self.path_to_logs)
        self.log = Log(self.path_to_logs)  # can be turned off
        self.player_name = player_name
        self.icon_name = icon_name

    def __getattr__(self, name):
        # plant, environment, model, time, seed, running, ...: read from the simulation
        simulation = self.__dict__.get("simulation")
        if simulation is None:
            raise AttributeError(name)
        return getattr(simulation, name)

    def force_end_game(self, message) -> dict:
        """End the game and close its log. Uploads nothing: see upload_score (issue #17)."""
        self.log.close_model_file()
        return {"path_to_logs": self.path_to_logs, "score": self.simulation.plant.seed_mass}

    def upload_score(self) -> bool:
        """Send name, icon, score and log to the high-score server. Only when the player
        asked for it on the end screen; never from tests or bots."""
        return scoring.upload_score(self.player_name, self.simulation.plant.seed_mass,
                                    self.path_to_logs, self.icon_name)

    # dt in seconds
    def update(self, message) -> dict:
        if not self.simulation.running:
            self.log.close_model_file()
            return {}
        game_state = self.simulation.step(message)
        self.log.append_model_row(**self.simulation.last_record)
        return game_state
