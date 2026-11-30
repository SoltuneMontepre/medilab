from odoo import api
from odoo.api import SUPERUSER_ID

from odoo.addons.sol_laboratory.constants.models import (
    MODEL_MACHINE_BOOKING,
    MODEL_MACHINE_METHOD,
    MODEL_PARAMETER_METHOD,
    MODEL_PARAMETER_METHOD_SAMPLE_TYPE,
    MODEL_SAMPLE_TYPE,
    MODEL_SAMPLING_REQUIREMENT,
    MODEL_TEST_PARAMETER,
)
from odoo.addons.sol_laboratory.services.model_lookup import reference_as

# Records of the demo catalog from before it followed the VILAS 677 scope that hold the keys of their replacements.
EARLIER_RECORDS = {
    MODEL_PARAMETER_METHOD_SAMPLE_TYPE: (
        "demo_parameter_method_sample_type_arsenic_icpms_bottled_water",
        "demo_parameter_method_sample_type_cadmium_icpms_bottled_water",
        "demo_parameter_method_sample_type_chromium_vi_colorimetry_bottled_water",
        "demo_parameter_method_sample_type_chromium_vi_colorimetry_surface_water",
        "demo_parameter_method_sample_type_coliforms_colony_bottled_water",
        "demo_parameter_method_sample_type_coliforms_mpn_surface_water",
        "demo_parameter_method_sample_type_lead_aas_cabbage",
        "demo_parameter_method_sample_type_lead_aas_lettuce",
        "demo_parameter_method_sample_type_lead_icpms_bottled_water",
        "demo_parameter_method_sample_type_lead_icpms_cabbage",
    ),
    MODEL_SAMPLING_REQUIREMENT: (
        "demo_sampling_requirement_chromium_vi_bottled_water",
        "demo_sampling_requirement_chromium_vi_surface_water",
        "demo_sampling_requirement_coliforms_mpn_bottled_water",
        "demo_sampling_requirement_e_coli_membrane_bottled_water",
        "demo_sampling_requirement_lead_icpms_bottled_water",
        "demo_sampling_requirement_lead_icpms_cabbage",
        "demo_sampling_requirement_lead_icpms_surface_water",
    ),
    MODEL_MACHINE_METHOD: (
        "demo_machine_method_icpms_metals",
        "demo_machine_method_incubator_2_coliform_colonies",
        "demo_machine_method_incubator_2_coliforms",
        "demo_machine_method_incubator_2_e_coli",
        "demo_machine_method_incubator_coliform_colonies",
        "demo_machine_method_incubator_coliforms",
        "demo_machine_method_incubator_e_coli",
        "demo_machine_method_uvvis_chromium_vi",
    ),
}
# The earlier ICP-MS run, whose bookings hold the testers at the time of the ICP-OES run that replaces it.
EARLIER_BOOKINGS = (
    "demo_machine_booking_icpms_arsenic_1",
    "demo_machine_booking_icpms_arsenic_2",
    "demo_machine_booking_icpms_cadmium_1",
    "demo_machine_booking_icpms_cadmium_2",
    "demo_machine_booking_icpms_lead_1",
    "demo_machine_booking_icpms_lead_2",
    "demo_machine_booking_icpms_lead_3",
)
# Records the earlier demo archived that the current one keeps in use.
EARLIER_ARCHIVED = {
    MODEL_SAMPLE_TYPE: "demo_sample_type_animal_feed",
    MODEL_TEST_PARAMETER: "demo_test_parameter_mercury",
}


def migrate(cr, _version):
    # An upgrade keeps the records of the earlier demo catalog, and the current catalog loads after this.
    env = api.Environment(cr, SUPERUSER_ID, {})
    for model, names in EARLIER_RECORDS.items():
        _records(env, model, names).unlink()
    _records(env, MODEL_MACHINE_BOOKING, EARLIER_BOOKINGS).filtered(
        lambda booking: booking.status == "scheduled"
    ).action_cancel()
    for model, name in EARLIER_ARCHIVED.items():
        _records(env, model, (name,)).filtered(lambda record: not record.active).write({"active": True})
    # The earlier demo kept this way archived on ISO 4832. Without its XML id the catalog creates the current way, the
    # colony count by TCVN 6848, and the earlier way stays archived.
    colony = reference_as(
        env[MODEL_PARAMETER_METHOD], "sol_demo.demo_parameter_method_coliforms_colony", raise_if_not_found=False
    )
    if colony and not colony.active:
        env["ir.model.data"].search(
            [("module", "=", "sol_demo"), ("name", "=", "demo_parameter_method_coliforms_colony")]
        ).unlink()


def _records(env, model, names):
    ids = [record.id for name in names if (record := env.ref(f"sol_demo.{name}", raise_if_not_found=False))]
    return env[model].browse(ids)
