from odoo import api
from odoo.api import SUPERUSER_ID

from odoo.addons.sol_laboratory.constants.models import (
    MODEL_APPROVAL_LEVEL,
    MODEL_LOCATION,
    MODEL_PERSON,
    MODEL_ROLE,
)
from odoo.addons.sol_laboratory.services.model_lookup import reference_as
from odoo.addons.sol_laboratory.services.translations import reload_vietnamese

CHANGED = [
    (MODEL_ROLE, "demo_role_lab_head"),
    (MODEL_APPROVAL_LEVEL, "demo_approval_level_test_report_change_request_lab_head"),
    (MODEL_APPROVAL_LEVEL, "demo_approval_level_test_report_signing_lab_head"),
    (MODEL_APPROVAL_LEVEL, "demo_approval_level_test_result_change_request_lab_head"),
    (MODEL_LOCATION, "demo_location_lab_head_office"),
]


def migrate(cr, _version):
    reload_vietnamese(cr, "sol_demo", CHANGED)
    # The lab head's job title is Giám đốc, unless someone changed the one the demo gave.
    env = api.Environment(cr, SUPERUSER_ID, {})
    lab_head = reference_as(env[MODEL_PERSON], "sol_demo.demo_person_lab_head", raise_if_not_found=False)
    if lab_head and lab_head.job_title == "Trưởng phòng thí nghiệm":
        lab_head.job_title = "Giám đốc"
