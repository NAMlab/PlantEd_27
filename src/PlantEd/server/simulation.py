"""The PlantEd simulation without network, files or score upload (plan step 1.6).

`Simulation` holds one game: plant, soil, weather and metabolic model. It takes the
player's choices and simulated time and returns the new state. It writes no files,
opens no connection and uploads nothing, so tests and bots can run it directly:

    from PlantEd.server.simulation import run_game
    result = run_game("summer_low_nitrate", seed=1)   # a full game, one call, no server
    print(result.seed_mass)

The websocket server (`server.py`) uses it through `game.Game`, which adds the log
file and the score upload for human players.
"""
import random
from dataclasses import dataclass, field

from PlantEd.constants import SIMULATION_STEP_SECONDS, START_GREEN_THUMBS, ROOT_GRID_SIZE, GAME_DAYS, \
    ROOT_COST, BRANCH_COST, LEAF_COST, FLOWER_COST, WATERING_CAN_COST, NITRATE_COST, Vmax, Km
from PlantEd.server.plant import Plant
from PlantEd.server.dynamic_model import DynamicModel
from PlantEd.server.environment import Environment

# hot, low precipitation, fast water drain
scenarios = {
    "summer_low_nitrate": {
        "weather_seed": 0.23171800215059546,
        "nitrate_percent": 0.2,
        "photon_peak": 2000,
        "filename": "data/cleaned_weather_summer.csv",
        },
    "summer_high_nitrate": {
        "weather_seed": 0.23171800215059546,
        "nitrate_percent": 50,
        "photon_peak": 2000,
        "filename": "data/cleaned_weather_summer.csv",
        },
    "spring_low_nitrate": {
        "weather_seed": 15,
        "nitrate_percent": 2,
        "photon_peak": 1000,
        "filename": "data/cleaned_weather_spring.csv",
        },
    "spring_high_nitrate": {
        "weather_seed": 15,
        "nitrate_percent": 50,
        "photon_peak": 1000,
        "filename": "data/cleaned_weather_spring.csv",
        },
    "fall_low_nitrate": {
        "weather_seed": 0.9255162147978742,
        "nitrate_percent": 2,
        "photon_peak": 1000,
        "filename": "data/cleaned_weather_fall.csv",
        },
    "fall_high_nitrate": {
        "weather_seed": 0.9255162147978742,
        "nitrate_percent": 50,
        "photon_peak": 1000,
        "filename": "data/cleaned_weather_fall.csv",
        }
    }

class Simulation:
    def __init__(self, level_name="spring_high_nitrate", seed=None, start_time=0,
                 resolution=SIMULATION_STEP_SECONDS, green_thumbs=START_GREEN_THUMBS):
        # Everything random in a game (currently the root shapes) comes from this generator,
        # so a game with the same seed and inputs gives the same result, whatever ran before.
        # The weather has its own seed per level. Without a seed, each game is different.
        self.seed = seed if seed is not None else random.SystemRandom().randrange(2**32)
        self.rng = random.Random(self.seed)
        self.level_name = level_name
        self.time = start_time
        self.resolution = resolution
        self.green_thumbs = green_thumbs
        self.time_left_from_last_simulation = 0  # seconds
        self.plant = Plant(ground_grid_resolution=ROOT_GRID_SIZE, rng=self.rng)
        self.environment = Environment(start_time=self.time, scenario=scenarios[level_name])
        self.model = DynamicModel(self.environment, self.plant)
        self.running = True
        # What the last step did, for a log file (see game.Game); None before the first step.
        self.last_record = None

    def check_game_end(self):
        if self.time / (60 * 60 * 24) >= GAME_DAYS:
            self.running = False

    # dt in seconds
    def step(self, message) -> dict:
        """Apply the player's choices, simulate message["delta_t"] seconds, return the state.

        message: {"delta_t": seconds, "growth_percentages": {...}, "shop_actions": {...}},
        the same message the client sends. After the game has ended it returns {}.
        """
        if not self.running:
            return {}
        self.check_game_end()
        delta_t = message["delta_t"]
        growth_percentages = message["growth_percentages"]

        self.time += delta_t
        n_simulations = int((delta_t + self.time_left_from_last_simulation) / self.resolution)
        self.time_left_from_last_simulation = (delta_t + self.time_left_from_last_simulation) % self.resolution
        #print(f"update game time: {self.time} with delta_T: {delta_t} and n_simulations: {n_simulations} and time_left: {self.time_left_from_last_simulation}")

        '''logger.debug(f"update game time: {self.time} with delta_T: {delta_t} and n_simulations: {n_simulations} "
                     f"and time_left: {self.time_left_from_last_simulation}")'''

        actions = [(action, content) for action, content in message.get("shop_actions", {}).items() if content is not None]
        '''for action in actions:
            logger.debug(f"shop actions from client: {action}")'''

        for action, content in message.get("shop_actions", {}).items():
            if content is not None:
                if action == "buy_watering_can":
                    if self.green_thumbs - WATERING_CAN_COST >= 0:
                        self.environment.increase_water_grid(content)
                        self.green_thumbs -= WATERING_CAN_COST
                elif action == "buy_nitrate":
                    if self.green_thumbs - NITRATE_COST >= 0:
                        self.environment.increase_nitrate_grid(content)
                        self.green_thumbs -= NITRATE_COST
                elif action == "buy_root":
                    for target in content["directions"]:
                        if self.green_thumbs - ROOT_COST >= 0:
                            self.plant.create_new_root(target)
                            self.green_thumbs -= ROOT_COST
                elif action == "buy_branch":
                    for i in range(content):
                        if self.green_thumbs - BRANCH_COST >= 0:
                            if self.plant.get_free_spots() > 0:
                                self.plant.create_new_branch()
                                self.green_thumbs -= BRANCH_COST
                elif action == "buy_leaf":
                    for i in range(content):
                        if self.green_thumbs - LEAF_COST >= 0:
                            if self.plant.get_free_spots() > 0:
                                self.plant.create_new_leaf()
                                self.green_thumbs -= LEAF_COST
                elif action == "buy_seed":
                    for i in range(content):
                        if self.green_thumbs - FLOWER_COST >= 0:
                            if self.plant.get_free_spots() > 0:
                                self.plant.create_new_seed()
                                self.green_thumbs -= FLOWER_COST

        for i in range(n_simulations):
            self.plant.update(self.resolution)
            self.environment.update(self.resolution)

            '''print(f"Leaf Mass: {self.plant.leaf_mass}, L Mass to grow: {self.plant.get_leaf_mass_to_grow()}, Max: {self.plant.leaf_mass + self.plant.get_leaf_mass_to_grow()} \n"
                  f"Stem Mass: {self.plant.stem_mass}, S Mass to grow: {self.plant.get_stem_mass_to_grow()}, Max: {self.plant.stem_mass + self.plant.get_stem_mass_to_grow()}\n"
                  f"Root Mass: {self.plant.root_mass}, R Mass to grow: {self.plant.get_root_mass_to_grow()}, Max: {self.plant.root_mass + self.plant.get_root_mass_to_grow()}\n"
                  f"Flower Mass: {self.plant.seed_mass}, F Mass to grow: {self.plant.get_seed_mass_to_grow()}, Max: {self.plant.seed_mass + self.plant.get_seed_mass_to_grow()}\n"
                  f"Overall Biomass: {self.plant.get_total_plant_mass()}"
                  )'''

            # min 0.1 percent for organs to grow
            percentages = {
                "leaf_percent": max(growth_percentages["leaf_percent"] if self.plant.get_leaf_mass_to_grow() > 0 else 0.1,0.1),
                "stem_percent": max(growth_percentages["stem_percent"] if self.plant.get_stem_mass_to_grow() > 0 else 0.1,0.1),
                "root_percent": max(growth_percentages["root_percent"] if self.plant.get_root_mass_to_grow() > 0 else 0.1,0.1),
                "seed_percent": len(self.plant.seeds) * 10 if self.plant.get_seed_mass_to_grow() > 0 else 0,
                "starch_percent": growth_percentages["starch_percent"],
                "stomata": growth_percentages["stomata"]
                }
            sum_percentages = sum(
                [value for key, value in percentages.items() if key != "starch_percent" and key != "stomata"]) + max(0, percentages["starch_percent"])
            if sum_percentages > 0:
                self.model.simulate(self.resolution, percentages)

        weather_state = self.environment.weather.get_weather_state(int(self.time / 3600))

        # Todo make for new roots
        nitrate_available_mm = self.environment.nitrate_grid.available_relative_mm(delta_t, self.plant.root_mass, Vmax, Km, self.plant.get_root_grid())
        water_available = self.environment.water_grid.available_absolute(self.plant.get_root_grid())

        self.last_record = dict(
            time=self.time,
            temperature=weather_state[0],
            sun_intensity=self.environment.get_sun_intensity(),
            humidity=weather_state[1],
            precipitation=weather_state[2],
            accessible_water=water_available,
            accessible_nitrate=nitrate_available_mm,
            leaf_biomass=self.plant.leaf_mass,
            stem_biomass=self.plant.stem_mass,
            root_biomass=self.plant.root_mass,
            seed_biomass=self.plant.seed_mass,
            starch_pool=self.plant.starch_pool,
            max_starch_pool=self.plant.max_starch_pool,
            water_pool=self.plant.water_pool,
            max_water_pool=self.plant.max_water_pool,
            leaf_percent=growth_percentages["leaf_percent"],
            stem_percent=growth_percentages["stem_percent"],
            root_percent=growth_percentages["root_percent"],
            seed_percent=growth_percentages["seed_percent"],
            starch_percent=growth_percentages["starch_percent"],
            n_leaves=len(self.plant.leafs),
            n_stems=len(self.plant.branches),
            n_roots=len(self.plant.roots),
            n_seeds=len(self.plant.seeds),
            green_thumbs=self.green_thumbs,
            open_spots=self.plant.get_free_spots(),
            action=actions,
        )

        if self.model.used_fluxes is not None:
            self.model.used_fluxes["nitrate_available"] = nitrate_available_mm

        game_state = {
            "running": self.running,
            "plant": self.plant.to_dict(),
            "environment": self.environment.to_dict(),
            "green_thumbs": self.green_thumbs,
            "used_fluxes": self.model.used_fluxes,
            "nitrate_available": nitrate_available_mm,
            "water_available": water_available,
            "gametime": self.time
            }

        return game_state


@dataclass
class GameResult:
    seed_mass: float  # gram, the score
    hours: int  # simulated hours
    states: list = field(default_factory=list)  # the state after each step, if kept


def balanced_player(simulation):
    """A simple default player: equal growth, no shop actions."""
    return {"delta_t": simulation.resolution,
            "growth_percentages": {"leaf_percent": 33, "stem_percent": 33, "root_percent": 33,
                                   "seed_percent": 0, "starch_percent": 0, "stomata": True},
            "shop_actions": {}}


def run_game(level_name="summer_low_nitrate", seed=None, player=balanced_player,
             keep_states=False, max_steps=None) -> GameResult:
    """Play one full game in this process: no server, no files, no score upload.

    player(simulation) -> message is called before every step; it sees the whole
    simulation and returns the same message the client would send.
    """
    simulation = Simulation(level_name=level_name, seed=seed)
    states, steps = [], 0
    while simulation.running and (max_steps is None or steps < max_steps):
        state = simulation.step(player(simulation))
        steps += 1
        if keep_states:
            states.append(state)
    return GameResult(seed_mass=simulation.plant.seed_mass, hours=int(simulation.time // 3600),
                      states=states)
