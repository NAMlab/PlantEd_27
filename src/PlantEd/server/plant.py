import json
import numpy as np

from PlantEd.constants import START_LEAF_BIOMASS_GRAM, START_STEM_BIOMASS_GRAM, \
    START_ROOT_BIOMASS_GRAM, START_SEED_BIOMASS_GRAM, MAXIMUM_LEAF_BIOMASS_GRAM, MAXIMUM_ROOT_BIOMASS_GRAM, \
    MAXIMUM_STEM_BIOMASS_GRAM, MAXIMUM_SEED_BIOMASS_GRAM, BRANCH_MASS_PER_SPOT, BRANCH_SPOTS_BASE, BRANCH_SPOTS_TOTAL
from PlantEd.constants import MAX_WATER_POOL_PER_GRAMM, saturated_water_vapour_mol_per_m3, \
    PERCENT_OF_POOL_USABLE_PER_SIMULATION_STEP, PERCENT_OF_MAX_POOL_USABLE_PER_SIMULATION_STEP, \
    MIMROMOL_STARCH_PER_GRAM_DRY_WEIGHT
from PlantEd.server.root_generator import RootGenerator


class Leaf:
    def __init__(self, id, mass):
        self.id = id
        self.mass = mass


class Branch:
    def __init__(self, id, mass, spots):
        self.id = id
        self.mass = mass
        self.spots = spots


class Root:
    def __init__(self, id, mass):
        self.id = id
        self.mass = mass


class Seed:
    def __init__(self, id, mass):
        self.id = id
        self.mass = mass


def distribute_growth(organs, delta_mass, max_mass, grown=None):
    """Split new biomass evenly between organs that are not full; mass is conserved.

    An organ that would pass max_mass is filled up, and the rest of its share goes to
    the other organs. Returns the biomass (gram) that did not fit into any organ.
    Organs that could take mass are appended to `grown` if a list is given.
    """
    if delta_mass <= 0:
        return 0.0
    growable = [organ for organ in organs if organ.mass < max_mass]
    if grown is not None:
        grown.extend(growable)
    # Fullest first, so that every later organ gets an equal share of what is left.
    growable.sort(key=lambda organ: max_mass - organ.mass)
    remaining = delta_mass
    for i, organ in enumerate(growable):
        share = remaining / (len(growable) - i)
        added = min(share, max_mass - organ.mass)
        organ.mass += added
        remaining -= added
    return remaining


class Plant:
    def __init__(self, ground_grid_resolution, rng=None):
        self.leafs: list[Leaf] = [Leaf(0, START_LEAF_BIOMASS_GRAM)]
        self.branches: list[Branch] = [Branch(0, START_STEM_BIOMASS_GRAM, BRANCH_SPOTS_BASE)]
        self.roots: list[Root] = []
        self.root_generator = RootGenerator(rng=rng)
        self.new_root_ids: list[int] = []
        self.roots.append(Root(0, START_ROOT_BIOMASS_GRAM))
        self.root_generator.generate_root_list(id=0, start_mass=START_ROOT_BIOMASS_GRAM/2)
        self.new_root_ids.append(0)

        self.seeds: list[Seed] = []
        self.seed_mass_base = START_SEED_BIOMASS_GRAM
        # Biomass made by the model that did not fit into the organs (gram, summed over the game).
        self.biomass_overflow = {"leaf": 0.0, "stem": 0.0, "root": 0.0, "seed": 0.0}



        #self.lsystem: LSystem = LSystem(
        #    root_grid=np.zeros(
        #        ground_grid_resolution,
        #    ),  # same resolution as environment grids
        #    water_grid_pos=(0, 900),  # hardcoded at ui [game.py 310]
        #)
        #self.lsystem.create_new_first_letter((0, 1), PLANT_POS, self.root_mass)
        #self.lsystem.update(self.root_mass)

        self.max_starch_pool = (self.get_total_plant_mass() * MIMROMOL_STARCH_PER_GRAM_DRY_WEIGHT)
        self.starch_pool = self.max_starch_pool  # mikromol
        self.max_water_pool = MAX_WATER_POOL_PER_GRAMM * self.get_total_plant_mass()
        self.water_pool = self.max_water_pool
        self.transpiration_factor = 0
        self.transpiration = 0

    ######################################################################
    # LEAF OPERATIONS
    ######################################################################
    @property
    def leaf_mass(self):
        leaf_mass = sum([leaf.mass for leaf in self.leafs])
        return leaf_mass

    def update_leaf_mass(self, delta_leaf_mass):
        self.biomass_overflow["leaf"] += distribute_growth(self.leafs, delta_leaf_mass, MAXIMUM_LEAF_BIOMASS_GRAM)

    def get_leaf_mass_to_grow(self) -> float:
        leaf_mass_to_grow = MAXIMUM_LEAF_BIOMASS_GRAM*len(self.leafs) - self.leaf_mass
        return leaf_mass_to_grow

    def create_new_leaf(self):
        id: int = len(self.leafs)
        self.leafs.append(Leaf(id, 0))

    ######################################################################
    # STEM OPERATIONS
    ######################################################################
    @property
    def stem_mass(self):
        stem_mass = sum([branch.mass for branch in self.branches])
        return stem_mass

    def update_stem_mass(self, delta_stem_mass):
        grown = []
        self.biomass_overflow["stem"] += distribute_growth(self.branches, delta_stem_mass, MAXIMUM_STEM_BIOMASS_GRAM,
                                                           grown=grown)
        for branch in grown:
            if branch.spots < (branch.mass / BRANCH_MASS_PER_SPOT + BRANCH_SPOTS_BASE) and branch.spots <= BRANCH_SPOTS_TOTAL:
                branch.spots += 1

    def get_free_spots(self) -> int:
        spots = sum(branch.spots for branch in self.branches)
        spots_occupied = sum([len(self.branches), len(self.leafs), len(self.seeds)]) - 1    # for the starting seed -> doesnt count, bu has to be in for the model
        return spots - spots_occupied     # -1 for the first branch

    def get_stem_mass_to_grow(self) -> float:
        return MAXIMUM_STEM_BIOMASS_GRAM*len(self.branches) - self.stem_mass

    def create_new_branch(self):
        id: int = len(self.branches)
        self.branches.append(Branch(id, 0, BRANCH_SPOTS_BASE))

    ######################################################################
    # ROOT OPERATIONS
    ######################################################################
    @property
    def root_mass(self):
        root_mass = sum([root.mass for root in self.roots])
        return root_mass

    def update_root_mass(self, delta_root_mass):
        self.biomass_overflow["root"] += distribute_growth(self.roots, delta_root_mass, MAXIMUM_ROOT_BIOMASS_GRAM)

    def get_root_mass_to_grow(self) -> float:
        return MAXIMUM_ROOT_BIOMASS_GRAM*len(self.roots) - self.root_mass

    def create_new_root(self, target):
        id = len(self.roots)
        self.new_root_ids.append(id)
        direction = target

        self.root_generator.generate_root_list(id=id, direction=direction, start_mass=0)
        self.roots.append(Root(id, 0))

    def get_root_grid(self) -> np.array:
        root_masses = [root.mass for root in self.roots]
        return self.root_generator.get_matrix_at_mass(root_masses)


    ######################################################################
    # SEED OPERATIONS
    ######################################################################
    @property
    def seed_mass(self):
        seed_mass = sum([seed.mass for seed in self.seeds]) + self.seed_mass_base
        return seed_mass

    def update_seed_mass(self, delta_seed_mass):
        self.biomass_overflow["seed"] += distribute_growth(self.seeds, delta_seed_mass, MAXIMUM_SEED_BIOMASS_GRAM)

    def get_seed_mass_to_grow(self) -> float:
        # Flowers only: seed_mass also contains the starting seed, which is not a flower.
        return MAXIMUM_SEED_BIOMASS_GRAM*len(self.seeds) - sum(seed.mass for seed in self.seeds)

    def create_new_seed(self):
        id: int = len(self.seeds)
        self.seeds.append(Seed(id, 0))

    def to_json(self) -> str:
        """
        Function that returns the plant object encoded in json. Using the
        from_json function a new plant object can be created whose instance
        variables are identical to those of the original object.

        Returns: A JSON string that contains all instance variables
        of the Plant Object.

        """
        return json.dumps(self.to_dict())

    def to_dict(self):
        """
        Function that returns the plant object encoded as :py:class:`dict`.
        Using the :py:meth:`from_dict` method a new plant object can be
        created whose instance variables are identical to those of the
        original object.

        Returns: The instance variables of the :py:class:`Plant` object
        encoded as a :py:class:`dict`.

        """
        root_ids = self.new_root_ids
        self.new_root_ids = []

        dic = {"leafs_biomass": [(leaf.id, leaf.mass) for leaf in self.leafs],
               "stems_biomass": [(branch.id, branch.mass, branch.spots) for branch in self.branches],
               "roots_biomass": [(root.id, root.mass) for root in self.roots],
               "seeds_biomass": [(seed.id, seed.mass) for seed in self.seeds],
               "starch_pool": self.starch_pool,
               "max_starch_pool": self.max_starch_pool,
               "root": self.root_generator.to_dict(root_ids=root_ids),
               "water_pool": self.water_pool,
               "max_water_pool": self.max_water_pool,
               "open_spots": self.get_free_spots(),
               }

        return dic

    def update(self, delta_t):
        pass

        # update root lsystem
    def update_starch_max(self, max_pool):
        if self.starch_pool > max_pool:
            self.starch_pool = max_pool
        self.max_starch_pool = max_pool

    def update_masses(
            self,
            delta_t: float,
            root_flux: float,
            stem_flux: float,
            leaf_flux: float,
            seed_flux: float,
            starch_out_flux: float,
            starch_in_flux: float):

        self.update_root_mass(root_flux * delta_t * self.root_mass)
        self.update_stem_mass(stem_flux * delta_t * self.stem_mass)
        self.update_leaf_mass(leaf_flux * delta_t * self.leaf_mass)
        self.update_seed_mass(seed_flux * delta_t * self.seed_mass)
        self.starch_pool -= (starch_in_flux * delta_t * self.stem_mass)
        self.starch_pool += (starch_out_flux * delta_t * self.stem_mass)

        self.update_starch_max(MIMROMOL_STARCH_PER_GRAM_DRY_WEIGHT * self.get_total_plant_mass())

        '''print(f"root_mass: {self.root_biomass}\n"
              f"stem mass: {self.stem_biomass}\n"
              f"leaf mass: {self.leaf_biomass}\n"
              f"seed_mass: {self.seed_biomass}\n"
              f"starch_pool: {self.starch_pool} or starch_max: {self.max_starch_pool}")'''

    def calc_available_starch_in_mol_per_gram_and_time(
            self,
            percentage: float,
            time_in_seconds: float,
    ) -> float:
        """
        Method that calculates the maximum extractable starch from the pool.
        This is done on the basis of a time period and the mass of the
        organ that has access to this reservoir. The value calculated
        here corresponds to the `upper_bound` within a
        The unit is micromol / (second * gram_of_organ).
        Args:
            percentage: The slider value of starch consumption UI
            time_in_seconds: The time span over which the pool is accessed in
                seconds.

        Returns: Maximum usable starch in micromol / (second * gram).
        """

        # Pool usage factors (see constants.py)
        value = min(self.starch_pool * PERCENT_OF_POOL_USABLE_PER_SIMULATION_STEP,
                    self.max_starch_pool * PERCENT_OF_MAX_POOL_USABLE_PER_SIMULATION_STEP)

        try:
            value = value / (
                    self.root_mass * time_in_seconds
            )
        except ZeroDivisionError as e:
            raise ValueError(
                f"Either the given time ({time_in_seconds})or the organic "
                f"mass ({self.root_mass}) are 0. "
                f"Therefore, the available micromole per time and "
                f"gram cannot be calculated."
            ) from e

        value = value * (abs(percentage) / 100)
        return value

    def calc_available_water_in_mol_per_gram_and_time(
            self,
            time_in_seconds: float,
    ) -> float:
        # Pool usage factors (see constants.py)
        value = min(
            self.water_pool * PERCENT_OF_POOL_USABLE_PER_SIMULATION_STEP,
            self.max_water_pool * PERCENT_OF_MAX_POOL_USABLE_PER_SIMULATION_STEP,
        )

        try:
            value = value / (self.get_total_plant_mass() * time_in_seconds)
        except ZeroDivisionError as e:
            raise ValueError(
                f"Either the given time ({time_in_seconds})or the organic "
                f"mass ({self.get_total_plant_mass()}) are 0. "
                f"Therefore, the available µmole per time and "
                f"gram cannot be calculated."
            ) from e

        return value

    def update_transpiration(
        self,
        co2_uptake_in_micromol_per_second_and_gram,
        weather_state,
        stomata_open: bool,
    ):
        K = 291.18
        RH = weather_state.humidity
        T = weather_state.temperature

        # Leaf assumed 2 °C warmer than the air, saturated inside.
        In_Concentration = saturated_water_vapour_mol_per_m3(T + 2)
        Out_Concentration = saturated_water_vapour_mol_per_m3(T)
        new_transpiration_factor = K * (In_Concentration - Out_Concentration * RH / 100)

        transpiration_factor = new_transpiration_factor

        transpiration = 0
        if stomata_open:
            if co2_uptake_in_micromol_per_second_and_gram > 0:
                transpiration = (
                    co2_uptake_in_micromol_per_second_and_gram * transpiration_factor
                )
        self.transpiration = transpiration  # in seconds and 1 gram

    def update_max_water_pool(self):
        self.max_water_pool = MAX_WATER_POOL_PER_GRAMM * self.get_total_plant_mass()

    def get_transpiration_in_micromol(self, delta_t: int):
        return self.transpiration * self.leaf_mass * delta_t

    def get_transpiration_in_micromol_per_second_and_gram(self):
        return self.transpiration

    def get_total_plant_mass(self):
        return self.leaf_mass + self.stem_mass + self.root_mass + self.seed_mass


