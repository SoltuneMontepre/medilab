import logging

from .demo_dispatches import REPORT_NAME
from .demo_generated_files import pdf_document
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_IR_MODEL_DATA,
    MODEL_RES_USERS,
    MODEL_SUBCONTRACT_DISPATCH,
)
from odoo.addons.sol_laboratory.services import laboratory_bucket
from odoo.addons.sol_laboratory.services.model_lookup import reference_as

_logger = logging.getLogger(__name__)

RECEIVED_DISPATCH = "sol_demo.demo_subcontract_dispatch_received_subcontractor"


def seed_subcontractor_upload(env):
    """Phương Bắc's person uploads its test report from the portal page of the dispatch it received with the result it
    entered, so the page lists the file and the head of Chemistry finds it in the sample's result folder. Seeded once,
    while the dispatch is received, no file of the subcontractor's people is on it and the laboratory files bucket
    answers."""
    if env.ref("sol_demo.demo_laboratory_file_subcontractor_report", raise_if_not_found=False):
        return
    dispatch = reference_as(env[MODEL_SUBCONTRACT_DISPATCH], RECEIVED_DISPATCH, raise_if_not_found=False)
    if not dispatch or dispatch.status != "received":
        return
    if not laboratory_bucket.is_ready():
        _logger.warning("The laboratory files bucket does not answer: the subcontractor's demo file is not seeded.")
        return
    user = reference_as(env[MODEL_RES_USERS], "sol_demo.demo_res_users_subcontractor")
    portal = dispatch.with_user(user)._portal_dispatches(user, dispatch.id)
    if not portal or any(portal._portal_files().values()):
        return
    sample = portal._portal_samples()[:1]
    report = pdf_document(
        f"Phiếu kết quả thử nghiệm {REPORT_NAME.removesuffix('.pdf')}",
        [
            f"{dispatch.subcontractor_id.partner_id.name}, {dispatch.subcontractor_id.accreditation_number}",
            f"Mẫu: {sample.code}, phiếu gửi {dispatch.code}",
            "Chỉ tiêu: Chì (Pb), SMEWW 3113B, GF-AAS",
            "Kết quả: 0,006 mg/L (LOQ 0,003 mg/L)",
        ],
    )
    version = portal._portal_upload(sample.id, REPORT_NAME, report)
    env[MODEL_IR_MODEL_DATA]._update_xmlids(
        [
            {"xml_id": xml_id, "record": record, "noupdate": True}
            for xml_id, record in (
                ("sol_demo.demo_laboratory_file_subcontractor_report", version.file_id),
                (f"sol_demo.demo_laboratory_file_version_subcontractor_report_{version.number}", version),
            )
        ]
    )
