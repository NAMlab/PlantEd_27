import functools
import hashlib
import logging
import pickle
from pathlib import Path

import cobra

from PlantEd import paths
from PlantEd.server.environment import Environment
from PlantEd.server.flux_problem import FluxProblem
from PlantEd.constants import Vmax, Km, SLA_IN_SQUARE_METER_PER_GRAM

fileDir = Path(__file__)
script_dir = fileDir.parent

# output
BIOMASS_ROOT = "Biomass_tx_root"
BIOMASS_STEM = "Biomass_tx_stem"
BIOMASS_LEAF = "Biomass_tx_leaf"
BIOMASS_SEED = "Biomass_tx_seed"
STARCH_OUT = "Starch_out_tx_stem"

# input
NITRATE = "Nitrate_tx_root"
WATER = "H2O_tx_root"
PHOTON = "Photon_tx_leaf"
CO2 = "CO2_tx_leaf"
STARCH_IN = "Starch_in_tx_stem"

# Reactions whose sum is maximised, and which share the allocation constraints.
ALLOCATION = [BIOMASS_ROOT, BIOMASS_STEM, BIOMASS_LEAF, BIOMASS_SEED, STARCH_OUT]
# Fluxes the game reads after each solve.
READ_FLUXES = ALLOCATION + [WATER, NITRATE, PHOTON, CO2, STARCH_IN]
# Organ pairs connected by transfer reactions; their coefficients scale with organ mass.
TRANSFERS = [("root", "stem"), ("stem", "leaf"), ("leaf", "seed")]

logger = logging.getLogger(__name__)


def transfer_reactions(model, organ_a, organ_b):
    """(reaction id, [(metabolite id, original sign)]) for transfers between two organs."""
    return [
        (r.id, [(m.id, 1 if c > 0 else -1) for m, c in r.metabolites.items()])
        for r in model.reactions.query(rf"\[{organ_a}\|{organ_b}\]")
    ]


SBML_FILE = script_dir.parent / "data/PlantEd_model.sbml"


@functools.lru_cache(maxsize=1)
def load_model() -> cobra.Model:
    """The metabolic model, read once per process; only read, never changed.

    Parsing the SBML file takes about 3 s, so the parsed model is kept as a pickle in the
    user's cache folder, named after the file's content and the COBRApy version: a changed
    model or library is read from the SBML file again (step 3.4)."""
    sbml = SBML_FILE.read_bytes()
    key = hashlib.sha256(sbml).hexdigest()[:16]
    cached = paths.cache_dir() / f"model_{key}_cobra{cobra.__version__}.pickle"
    if cached.exists():
        try:
            with open(cached, "rb") as f:
                return pickle.load(f)
        except Exception:  # damaged or from another version: read the SBML file again
            logger.warning("model cache %s unreadable, reading SBML", cached)
    model = cobra.io.read_sbml_model(SBML_FILE)
    try:
        temporary = cached.with_suffix(".tmp")
        with open(temporary, "wb") as f:
            pickle.dump(model, f, protocol=pickle.HIGHEST_PROTOCOL)
        temporary.replace(cached)  # never leave a half-written cache behind
    except OSError:
        logger.warning("could not write model cache %s", cached)
    return model


class DynamicModel:
    def __init__(
            self,
            environment,
            plant,
            model=None,
            start_time=0
            ):
        if model is None:
            model = load_model()
        self.environment: Environment = environment
        self.plant = plant
        # The COBRApy model is only read; the linear program lives in HiGHS.
        self.lp = FluxProblem(model, objective_reactions=ALLOCATION, ratio_reactions=ALLOCATION)
        self.transfers = {pair: transfer_reactions(model, *pair) for pair in TRANSFERS}
        for pair, reactions in self.transfers.items():
            assert reactions, f"No transfer reactions found between {pair}"
        self.time = start_time
        self.used_fluxes = None
        self.solver_status = None  # status of the last solve, "optimal" if all went well
        self.failed_solves = 0

        # initial percentages to set constraints
        percentages = {
            "root_percent": 1,
            "stem_percent": 0,
            "leaf_percent": 0,
            "seed_percent": 0,
            "starch_percent": 0,
            "stomata": False,
            }

        self.update_constraints(percentages)
        self.init_bounds()

    def to_dict(self):
        pass

    def update_bounds(self, delta_t: int, percentages: dict):
        """
        Bounds are normalized to gram/gram*second
        """
        # update bounds: nitrate, water, photon, co2, starch
        # co2
        if percentages["stomata"]:
            self.set_bounds(CO2, (-1000, 1000))
        else:
            self.set_bounds(CO2, (-1000, 0))

        # starch
        # STARCH_OUT stays 1000, since the plant is allowed to produce it anytime
        if percentages["starch_percent"] > 0:
            self.set_bounds(STARCH_IN, (0, 0))
        else:
            upper_bound_starch_in = self.plant.calc_available_starch_in_mol_per_gram_and_time(
                percentage=percentages["starch_percent"],
                time_in_seconds=delta_t
                )
            self.set_bounds(STARCH_IN, (0, upper_bound_starch_in))

        # nitrate
        root_grid = self.plant.get_root_grid()
        nitrate_upper_bound_env_pool = self.environment.nitrate_grid.available_relative_mm(
            time_seconds=delta_t,
            g_root=self.plant.root_mass,
            v_max=Vmax,
            k_m=Km,
            root_grid=root_grid,
            )
        self.set_bounds(NITRATE, (-1000, nitrate_upper_bound_env_pool))

        # photon
        photon_upper_bound = (self.plant.leaf_mass * SLA_IN_SQUARE_METER_PER_GRAM  # m^2
                              * self.environment.micromol_photon_per_square_meter(self.time, self.time + delta_t)
                              ) / self.plant.leaf_mass  # g_organ -> normalize?
        self.set_bounds(PHOTON, (0, photon_upper_bound))

        # water
        water_upper_bound_plant_pool = (
            self.plant.calc_available_water_in_mol_per_gram_and_time(delta_t)
        )

        water_upper_bound_env_pool = self.environment.water_grid.available_absolute(
            root_grid=root_grid
            ) / (self.plant.root_mass * delta_t)

        transpiration_per_second_and_gram = self.plant.get_transpiration_in_micromol_per_second_and_gram()
        max_usable_water = max(
            water_upper_bound_plant_pool + water_upper_bound_env_pool - transpiration_per_second_and_gram, 0
            )

        self.set_bounds(WATER, (-1000, max_usable_water))

    def normalize_model(self):
        """Scale transfer reactions with organ masses (fluxes are per gram of organ).

        A transfer from organ a to organ b gets coefficient -mass_b on the metabolite
        in a and +mass_a on the metabolite in b.
        """
        mass = {
            "root": self.plant.root_mass,
            "stem": self.plant.stem_mass,
            "leaf": self.plant.leaf_mass,
            "seed": self.plant.seed_mass,
        }
        for (a, b), reactions in self.transfers.items():
            assert mass[a] > 0 and mass[b] > 0, f"Organ masses must be positive: {a}, {b}"
            for reaction_id, metabolites in reactions:
                for metabolite_id, sign in metabolites:
                    self.lp.set_coefficient(metabolite_id, reaction_id, mass[a] if sign > 0 else -mass[b])

    def simulate(self, delta_t, percentages):
        # slim optimize best case
        self.update_bounds(delta_t, percentages)
        self.update_constraints(percentages)
        print(f"Inputs: \n"
              f"Water: {self.get_bounds(WATER)} \n"
              f"nitrate: {self.get_bounds(NITRATE)} \n"
              f"starch_in: {self.get_bounds(STARCH_IN)} with a pool of {self.plant.starch_pool} \n"
              f"co2: {self.get_bounds(CO2)} \n"
              f"photon: {self.get_bounds(PHOTON)} \n"
              )

        self.normalize_model()
        result = self.lp.solve(READ_FLUXES)
        self.solver_status = result.status
        if not result.optimal:
            # No usable solution: this step has no metabolism (all fluxes 0).
            self.failed_solves += 1
            logger.warning("No optimal solution at t=%s s (status %s); step uses zero fluxes",
                           self.time, result.status)
        flux = result.fluxes

        water_flux = flux[WATER]
        nitrate_flux = flux[NITRATE]
        photon_flux = flux[PHOTON]
        starch_in = flux[STARCH_IN]
        co2 = flux[CO2]

        water_used = max(0, water_flux / self.get_bounds(WATER)[1]) if self.get_bounds(WATER)[1] > 0 else 0
        nitrate_used = nitrate_flux / self.get_bounds(NITRATE)[1] if self.get_bounds(NITRATE)[1] > 0 else 0
        starch_in_used = starch_in / self.get_bounds(STARCH_IN)[1] if self.get_bounds(STARCH_IN)[1] > 0 else 0
        co2_used = co2 / self.get_bounds(CO2)[1] if self.get_bounds(CO2)[1] > 0 else 0
        photon_used = photon_flux / self.get_bounds(PHOTON)[1] if self.get_bounds(PHOTON)[1] > 0 else 0
        '''print(f"Percentage used of available: \n"
              f"water_used: {water_used} of pool: \n"
              f"nitrate_used: {nitrate_used} \n"
              f"starch_in_used: {starch_in_used} \n"
              f"co2_used: {co2_used} \n"
              f"photon_used: {photon_used} \n"
              )'''

        self.used_fluxes = {
            "water_used": water_used,
            "nitrate_used": nitrate_used,
            "starch_in_used": starch_in_used,
            "co2_used": co2_used,
            "photon_used": photon_used
            }

        root_flux = flux[BIOMASS_ROOT]
        stem_flux = flux[BIOMASS_STEM]
        leaf_flux = flux[BIOMASS_LEAF]
        seed_flux = flux[BIOMASS_SEED]

        starch_out_flux = flux[STARCH_OUT]
        starch_in_flux = flux[STARCH_IN]

        co2_flux = flux[CO2]

        print(f"Output: \n"
              f"water_flux: {water_flux} \n"
              f"nitrate_flux: {nitrate_flux} \n"
              f"root_flux: {root_flux} \n"
              f"stem_flux: {stem_flux} \n"
              f"leaf_flux: {leaf_flux} \n"
              f"seed_flux: {seed_flux} \n"
              f"starch_out_flux: {starch_out_flux} \n"
              f"starch_in_flux: {starch_in_flux} \n"
              )
        self.update_plant(delta_t, percentages["stomata"], root_flux, stem_flux, leaf_flux, seed_flux, starch_out_flux,
                          starch_in_flux, co2_flux)

        water_per_second = water_flux * self.plant.root_mass
        nitrate_per_second = nitrate_flux * self.plant.root_mass
        self.update_environment(delta_t, water_per_second, nitrate_per_second)

        self.time += delta_t

    def update_environment(self, delta_t, water_per_second, nitrate_per_second):
        # -> drain from ground, else take from pool -> try to fill pool
        root_grid = self.plant.get_root_grid()

        # update water
        water_intake = water_per_second * delta_t  # solution.fluxes[WATER] * delta_t * self.plant.root_biomass
        water_upper_bound_env_pool = self.environment.water_grid.available_absolute(
            root_grid=root_grid
            )


        used_water = water_intake + self.plant.get_transpiration_in_micromol(delta_t=delta_t)

        '''print(f"SOIL_AVAILABLE: {water_upper_bound_env_pool},\n"
              f"WATER IN PLANT: {self.plant.water_pool}, \n"
              f"WATER NEEDED: {used_water}\n"
              f"PLANT NEEDS: {water_intake}\n"
              f"TRANSPIRATION: {self.plant.get_transpiration_in_micromol(delta_t=delta_t)}\n"
              f"TANSPIRATION CALCULATION,CO2 FLUX: {self.model.reactions.get_by_id(CO2).flux} LEAF_MASS: {self.plant.leaf_mass}, DELTA_T {delta_t}, TRANSPIRATION: {self.plant.transpiration} \n"
              f"FOR DELTA_T: {delta_t}")'''

        if used_water > water_upper_bound_env_pool:
            taken_from_internal_pool = used_water - water_upper_bound_env_pool
            if self.plant.water_pool - taken_from_internal_pool < 0:
                taken_from_internal_pool -= self.plant.water_pool
                self.plant.water_pool = 0
            else:
                self.plant.water_pool -= taken_from_internal_pool
            used_water -= taken_from_internal_pool

        self.environment.water_grid.drain(amount=used_water, root_grid=root_grid)
        missing_water = self.plant.max_water_pool - self.plant.water_pool
        available_water = self.environment.water_grid.available_absolute(
            root_grid=root_grid
            )
        diff = min(missing_water, available_water)
        self.environment.water_grid.drain(amount=diff, root_grid=root_grid)
        self.plant.water_pool += diff

        '''print(f"AFTER WATER CALCS \n"
              f"SOIL_AVAILABLE: {water_upper_bound_env_pool},\n"
              f"WATER IN PLANT: {self.plant.water_pool}, \n"
              f"WATER NEEDED: {used_water}\n"
              f"PLANT NEEDS: {water_intake}\n"
              f"TRANSPIRATION: {self.plant.get_transpiration_in_micromol(delta_t=delta_t)}")'''

        # update nitrate
        nitrate_intake = nitrate_per_second * delta_t  # solution.fluxes[NITRATE] * delta_t * self.plant.root_biomass
        self.environment.nitrate_grid.drain(amount=nitrate_intake, root_grid=root_grid)

    def update_plant(self, delta_t, stomata_open, root_flux, stem_flux, leaf_flux, seed_flux, starch_out_flux,
                     starch_in_flux, co2_flux):
        # update max pools based on mass
        weather_state = self.environment.weather.get_weather_state(int(self.time / 3600))
        self.plant.update_transpiration(
            co2_uptake_in_micromol_per_second_and_gram=co2_flux,
            stomata_open=stomata_open,
            weather_state=weather_state,
            )
        self.plant.update_masses(delta_t, root_flux, stem_flux, leaf_flux, seed_flux, starch_out_flux, starch_in_flux)
        self.plant.update_max_water_pool()

    def init_bounds(self):
        self.set_bounds(WATER, (-1000, 1000))
        self.set_bounds(NITRATE, (0, 1000))
        self.set_bounds(PHOTON, (0, 0))
        self.set_bounds(CO2, (-1000, 0))
        self.set_bounds(STARCH_OUT, (0, 1000))
        self.set_bounds(STARCH_IN, (0, 0))

    def set_bounds(self, reaction, bounds):
        self.lp.set_bounds(reaction, bounds)

    def get_bounds(self, reaction):
        return self.lp.get_bounds(reaction)

    def update_constraints(self, percentages):
        """Allocation: switch organ and starch reactions on or off and fix their ratios.

        For every pair of active reactions i, j:
        flux_i * mass_i / percent_i = flux_j * mass_j / percent_j.
        """
        constraint_starch_percentage = min(max(percentages["starch_percent"], 0), 95)
        percentage = [
            float(percentages["root_percent"]),
            float(percentages["stem_percent"]),
            float(percentages["leaf_percent"]),
            float(percentages["seed_percent"]),
            float(constraint_starch_percentage),
        ]
        mass_organ = [
            self.plant.root_mass,
            self.plant.stem_mass,
            self.plant.leaf_mass,
            self.plant.seed_mass,
            self.plant.stem_mass,
        ]
        weights = []
        for reaction, p, mass in zip(ALLOCATION, percentage, mass_organ):
            # A reaction with 0 % cannot carry flux; otherwise it may export.
            self.set_bounds(reaction, (0, 0) if p == 0 else (0, 1000))
            weights.append(None if p == 0 else mass / p)
        self.lp.set_ratios(weights)
