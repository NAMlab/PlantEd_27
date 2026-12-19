"""Simple scripted bots (plan step 2.3).

A bot is called once per step with the whole simulation and returns the message a
human player's client would send: slider values, stomata and shop actions. Bots use
only `server/simulation.py`, so they never start a server, write files or upload a
score. They are baselines for testing and for the RL bots of Phase 5, not good players.

    from PlantEd.bots import BOTS, run_bot
    result = run_bot("nature_like", "summer_low_nitrate", seed=1)
    result.seed_mass

Shop rules (constants.py): a game has START_GREEN_THUMBS (25) green thumbs and earns
none; leaf, branch and root cost 2, the watering can 1, fertiliser 3, flowers 0. New
leaves, branches and flowers need a free spot on a branch.
"""
import random

from PlantEd import constants as c
from PlantEd.server.simulation import GameResult, Simulation

DAY = 24 * 3600


def hour_of_day(simulation):
    return int(simulation.time // 3600) % 24


def game_day(simulation):
    return int(simulation.time // DAY)


def is_day(simulation):
    return 8 <= hour_of_day(simulation) < 20  # the light curve: sunrise 08:00, sunset 20:00


def message(simulation, leaf=33, stem=33, root=34, starch=0, stomata=True, shop=None):
    """starch > 0: share of growth stored as starch; starch < 0: use the pool (-100 = as fast as allowed)."""
    return {"delta_t": simulation.resolution, "shop_actions": shop or {},
            "growth_percentages": {"leaf_percent": leaf, "stem_percent": stem, "root_percent": root,
                                   "seed_percent": 0, "starch_percent": starch, "stomata": stomata}}


class Bot:
    """Base class: a bot is a callable simulation -> message, with its own random generator."""
    name = "bot"
    description = ""

    def __init__(self, seed=0):
        self.rng = random.Random(seed)

    def __call__(self, simulation):
        raise NotImplementedError

    def afford(self, simulation, cost):
        return simulation.green_thumbs >= cost

    def free_spots(self, simulation):
        return simulation.plant.get_free_spots()


class IdleBot(Bot):
    name = "idle"
    description = "Equal sliders, stomata open, no starch use, never buys anything."

    def __call__(self, simulation):
        return message(simulation)


class RandomBot(Bot):
    name = "random"
    description = "Random sliders, starch and stomata every hour; a random affordable purchase in 1 of 10 hours."

    def __call__(self, simulation):
        rng = self.rng
        weights = [rng.random() for _ in range(3)]
        total = sum(weights)
        shop = {}
        if rng.random() < 0.1:
            choice = rng.choice(["buy_leaf", "buy_branch", "buy_root", "buy_seed", "buy_watering_can", "buy_nitrate"])
            cost = {"buy_leaf": c.LEAF_COST, "buy_branch": c.BRANCH_COST, "buy_root": c.ROOT_COST,
                    "buy_seed": c.FLOWER_COST, "buy_watering_can": c.WATERING_CAN_COST,
                    "buy_nitrate": c.NITRATE_COST}[choice]
            if self.afford(simulation, cost):
                if choice in ("buy_leaf", "buy_branch", "buy_seed"):
                    shop[choice] = 1
                elif choice == "buy_root":
                    shop[choice] = {"directions": [(rng.uniform(-1, 1), 1)]}
                elif choice == "buy_watering_can":
                    shop[choice] = {"cells": [1 / 20] * 20}
                else:
                    shop[choice] = {"cells": [[rng.randrange(20), 0, 1.0]]}
        return message(simulation, *[100 * w / total for w in weights], starch=rng.uniform(-100, 100),
                       stomata=rng.random() < 0.8, shop=shop)


class BalancedBot(Bot):
    name = "balanced"
    description = ("Equal sliders; stores starch by day and uses it at night; a leaf a day while two "
                   "spots stay free, a branch every 4th day (keeping 5 thumbs for water), water every "
                   "3rd day; flowers on all free spots from day 12.")

    def __call__(self, simulation):
        hour, day, shop = hour_of_day(simulation), game_day(simulation), {}
        # Leaves only while two spots stay free, a branch every 4th day for more spots:
        # flowers need free spots later (all spots full of leaves gave no flowers at all).
        if hour == 10 and day < 12 and simulation.green_thumbs - c.LEAF_COST >= 5 \
                and self.free_spots(simulation) > 2:
            shop["buy_leaf"] = 1
        if hour == 9 and day % 4 == 3 and day < 12 and simulation.green_thumbs - c.BRANCH_COST >= 5 \
                and self.free_spots(simulation) > 0:
            shop["buy_branch"] = 1
        if hour == 11 and day % 3 == 2 and self.afford(simulation, c.WATERING_CAN_COST):
            shop["buy_watering_can"] = {"cells": [0.0] * 8 + [0.25] * 4 + [0.0] * 8}  # around the stem
        if day >= 12 and self.free_spots(simulation) > 0:
            shop["buy_seed"] = self.free_spots(simulation)
        return message(simulation, starch=20 if is_day(simulation) else -100, shop=shop)


class FlowersOnlyBot(Bot):
    name = "flowers_only"
    description = ("Fills every free spot with a flower from the first hour and gives the other organs "
                   "no share (the game keeps 0.1 %); starch by day, used at night.")

    def __call__(self, simulation):
        shop = {"buy_seed": self.free_spots(simulation)} if self.free_spots(simulation) > 0 else {}
        return message(simulation, leaf=0, stem=0, root=0, starch=20 if is_day(simulation) else -100, shop=shop)


class NatureLikeBot(Bot):
    """An annual plant's life history, as in Arabidopsis thaliana.

    - Vegetative phase (rosette): leaves and roots, no stem (until plant day VEGETATIVE_UNTIL).
    - Bolting: the flowering stem grows and branches (until plant day FLOWERING_FROM).
    - Reproduction: flowers on every free spot; little growth elsewhere.
    - Day and night: part of daytime growth goes into starch, used up at night, as
      Arabidopsis does to avoid carbon starvation at night (Smith & Stitt 2007,
      Plant Cell Environ 30:1126; Graf et al. 2010, PNAS 107:9458).
    - Stomata open by day, closed at night, and closed at midday under water stress.
    - It uses no watering can or fertiliser: plants in nature cannot buy water.
    The phase days are plant ages (the clock shows START_DAY to LAST_DAY); they are a
    rough choice for a 35-day season, not fitted.
    """
    name = "nature_like"
    description = ("Arabidopsis-like life history: rosette (leaves, roots), then bolting (stem, branch), "
                   "then flowers; starch stored by day and used at night; stomata closed at night and at "
                   "midday under water stress; no watering or fertiliser.")
    VEGETATIVE_UNTIL = 21
    FLOWERING_FROM = 25

    def __call__(self, simulation):
        plant, hour = simulation.plant, hour_of_day(simulation)
        age = c.START_DAY + game_day(simulation)
        shop = {}
        water_stress = plant.water_pool < 0.5 * plant.max_water_pool
        stomata = is_day(simulation) and not (water_stress and 12 <= hour < 16)
        starch = 30 if is_day(simulation) else -100

        if age < self.VEGETATIVE_UNTIL:
            if hour == 10 and self.free_spots(simulation) > 1 and self.afford(simulation, c.LEAF_COST + 6):
                shop["buy_leaf"] = 1  # keep a spot and thumbs for the branch and a root
            if hour == 9 and age == c.START_DAY + 3 and self.afford(simulation, c.ROOT_COST):
                shop["buy_root"] = {"directions": [(0.5, 1)]}  # down and to the side
            return message(simulation, leaf=55, stem=5, root=40, starch=starch, stomata=stomata, shop=shop)
        if age < self.FLOWERING_FROM:
            if hour == 9 and self.afford(simulation, c.BRANCH_COST) and self.free_spots(simulation) > 0 \
                    and len(plant.branches) < 3:
                shop["buy_branch"] = 1
            return message(simulation, leaf=15, stem=65, root=20, starch=starch, stomata=stomata, shop=shop)
        if self.free_spots(simulation) > 0:
            shop["buy_seed"] = self.free_spots(simulation)
        return message(simulation, leaf=10, stem=10, root=10, starch=starch, stomata=stomata, shop=shop)


BOTS = {bot.name: bot for bot in (IdleBot, RandomBot, BalancedBot, FlowersOnlyBot, NatureLikeBot)}


def run_bot(bot_name, level_name, seed=1, keep_states=False, max_steps=None) -> GameResult:
    """Play one full game with a bot; seed sets both the game and the bot."""
    bot = BOTS[bot_name](seed=seed)
    simulation = Simulation(level_name=level_name, seed=seed)
    states, steps = [], 0
    while simulation.running and (max_steps is None or steps < max_steps):
        state = simulation.step(bot(simulation))
        steps += 1
        if keep_states:
            states.append(state)
    return GameResult(seed_mass=simulation.plant.seed_mass, hours=int(simulation.time // 3600), states=states)
