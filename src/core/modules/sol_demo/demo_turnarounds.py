from odoo.addons.sol_laboratory.constants.models import MODEL_PARAMETER_METHOD
from odoo.addons.sol_laboratory.services.model_lookup import reference_as

# Working days the demo parameter-method XML defines for each demo way of testing.
TURNAROUNDS = {
    "lead_aas": 5,
    "lead_icpms": 5,
    "lead_subcontracted": 6,
    "coliforms_mpn": 5,
    "coliforms_colony": 4,
    "e_coli_membrane": 4,
    "e_coli_colony": 4,
    "ph_water": 2,
    "ph_soil": 3,
    "chlorpyrifos_quechers": 7,
    "chlorpyrifos_ug": 9,
    "chromium_vi_colorimetry": 3,
    "cadmium_icpms": 5,
    "arsenic_icpms": 5,
}


def restore_turnarounds(env):
    """Give the demo ways of testing that have no standard turnaround the one of the XML; a set one is kept."""
    methods = env[MODEL_PARAMETER_METHOD]
    for name, days in TURNAROUNDS.items():
        way = reference_as(methods, f"sol_demo.demo_parameter_method_{name}", raise_if_not_found=False)
        if way and not way.turnaround_days:
            way.turnaround_days = days
