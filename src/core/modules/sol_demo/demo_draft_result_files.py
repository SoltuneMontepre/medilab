import logging

from .demo_generated_files import pdf_document, peak_image
from .demo_laboratory_content import content_writer
from .demo_outsourcing_showcase import DRAFT_RESULT
from odoo.addons.sol_laboratory.constants.approvals import STATE_NONE
from odoo.addons.sol_laboratory.constants.laboratory_files import RESULT, UPLOADED
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_IR_MODEL_DATA,
    MODEL_LABORATORY_FILE,
    MODEL_LABORATORY_FOLDER,
    MODEL_RES_USERS,
    MODEL_TEST_RESULT,
)
from odoo.addons.sol_laboratory.services import laboratory_bucket
from odoo.addons.sol_laboratory.services.model_lookup import reference_as

_logger = logging.getLogger(__name__)

# The files of the draft result, by the end of their xml id, in the order they are uploaded.
DRAFT_RESULT_FILES = ("pdf", "png", "csv")


def seed_draft_result_files(env):
    """The tester uploads the AAS measurement report, the absorbance peak and the concentration export of the lead test
    with a draft result into its sample's result folder and links them to the result, so its Files card previews a PDF
    and an image beside a CSV. Seeded once, while the result is a draft and the laboratory files bucket answers."""
    if env.ref("sol_demo.demo_laboratory_file_outsourcing_draft_pdf", raise_if_not_found=False):
        return
    result = reference_as(env[MODEL_TEST_RESULT], DRAFT_RESULT, raise_if_not_found=False)
    if not result or result.status != STATE_NONE:
        return
    if not laboratory_bucket.is_ready():
        _logger.warning("The laboratory files bucket does not answer: the draft result's demo files are not seeded.")
        return
    users = env[MODEL_RES_USERS]
    tester = reference_as(users, "sol_demo.demo_res_users_tester")
    head = reference_as(users, "sol_demo.demo_res_users_head_of_department")
    sample = result.sample_id
    folder = env[MODEL_LABORATORY_FOLDER].sudo().search(
        [("sample_id", "=", sample.id), ("category", "=", RESULT)], limit=1
    ) or sample._create_laboratory_folders(head).filtered(lambda row: row.category == RESULT)
    folder._add_member(tester.id)
    machine = result.sudo().machine_id.name or "AAS"
    contents = {
        "pdf": (
            f"AAS/{sample.code}-Pb-bao-cao-do.pdf",
            pdf_document(
                f"Báo cáo đo AAS – {sample.code}",
                [
                    f"Máy: {machine}, lò graphit, đèn cathode rỗng Pb 283,3 nm",
                    "Phương pháp: SMEWW 3113B",
                    "Đường chuẩn: 0; 5; 10; 20 µg/L, r = 0,9994",
                    "Độ hấp thu trung bình: 0,0612 (3 lần đo, RSD 1,8 %)",
                    "Nồng độ: 4,0 µg/L = 0,004 mg/L",
                ],
            ),
        ),
        "png": (
            f"AAS/{sample.code}-Pb-pic-hap-thu.png",
            peak_image(f"Pb 283,3 nm – {sample.code}", "Thời gian (s)"),
        ),
        "csv": (f"AAS/{sample.code}-Pb-nong-do.csv", f"mau,do_hap_thu,nong_do_ppb\n{sample.code},0.0612,4.0\n"),
    }
    store = content_writer(env)
    records = []
    for key in DRAFT_RESULT_FILES:
        path, content = contents[key]
        file = env[MODEL_LABORATORY_FILE]._get_or_create(folder, path)
        version = file._add_version(content=store(content), source=UPLOADED, user=tester)
        result.with_user(tester)._link_file_version(version)
        records += [
            (f"demo_laboratory_file_outsourcing_draft_{key}", file),
            (f"demo_laboratory_file_version_outsourcing_draft_{key}_{version.number}", version),
        ]
    env[MODEL_IR_MODEL_DATA]._update_xmlids(
        [{"xml_id": f"sol_demo.{xml_id}", "record": record, "noupdate": True} for xml_id, record in records]
    )
