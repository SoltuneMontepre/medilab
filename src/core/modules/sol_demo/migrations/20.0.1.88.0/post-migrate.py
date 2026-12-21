import hashlib
import io

from lxml import etree

from odoo import api
from odoo.api import SUPERUSER_ID
from odoo.tools import file_open
from odoo.tools.binary import BinaryBytes
from odoo.tools.convert import convert_xml_import

from odoo.addons.sol_demo.demo_method_texts import seed_method_texts
from odoo.addons.sol_laboratory.constants.models import MODEL_ACCREDITATION_CERTIFICATE, MODEL_REGULATION
from odoo.addons.sol_laboratory.services.model_lookup import reference_as
from odoo.addons.sol_laboratory.services.translations import reload_vietnamese
from odoo.addons.sol_onboarding.constants.models import MODEL_ONBOARDING_ORGANISATION, MODEL_ONBOARDING_RUN

# The records the pre-migration marks for loading again from the data files while they hold what the demo gave.
CERTIFICATES = (
    "demo_accreditation_certificate_valid",
    "demo_accreditation_certificate_testing_registration",
    "demo_accreditation_certificate_designation",
    "demo_accreditation_certificate_environmental_monitoring",
)
OTHERS = (
    "demo_onboarding_organisation_chan_nam",
    "demo_onboarding_snapshot_organisation_earlier",
    "demo_onboarding_snapshot_organisation",
    "demo_onboarding_snapshot_food",
    "demo_onboarding_snapshot_environment",
    "demo_onboarding_snapshot_cosmetics",
    "demo_ir_attachment_onboarding_organisation_earlier",
    "demo_ir_attachment_onboarding_organisation",
    "demo_ir_attachment_onboarding_food",
    "demo_ir_attachment_onboarding_environment",
    "demo_ir_attachment_onboarding_cosmetics",
    "demo_onboarding_staged_record_certificate_vilas_677_earlier",
    "demo_onboarding_staged_record_certificate_vilas_677",
    "demo_onboarding_staged_record_certificate_vilas_238",
    "demo_onboarding_staged_record_certificate_vilas_1257",
    "demo_onboarding_staged_record_testing_method_tcvn_6492",
    "demo_onboarding_staged_record_testing_method_tcvn_8126",
    "demo_onboarding_staged_record_testing_method_tcvn_6658",
    "demo_onboarding_staged_record_parameter_method_lead_aas_food",
    "demo_onboarding_staged_record_parameter_method_lead_microwave_earlier",
    "demo_onboarding_staged_record_parameter_method_lead_microwave",
    "demo_onboarding_staged_record_parameter_method_gross_alpha",
    "demo_job_item_onboarding_crawl_pending",
)
# The SHA-256 of each illustrative page the demo gave its records of real organisations, under their names now and
# before; their documents come from the private store instead.
ILLUSTRATIVE_PAGES = {
    "demo_accreditation_certificate_valid": {"61286499bf8f7c2dc78f9b4ebe6b2e05d83d65b045a0081e5573a07a9ba56409"},
    "demo_accreditation_certificate_designation": {
        "1ed6e942987a8981fc401e336b9562f2a65fd83573b15f76227a55cc40fe8b5f",
        "2392192b0786cb62e93a954f63c6e54cb3f744ca8098f8e32276d33aca06e4e5",
    },
    "demo_accreditation_certificate_environmental_monitoring": {
        "05d0530ed1cd76c888bc8d0f7f4055837b860983ce376a9014f841c93b533baf",
        "e108e505015af3f3acd0b250c00eeda11247a89951745811e07121d421e06526",
    },
}
# The addresses the demo runs' logs name, as they are now.
LOG_ADDRESSES = {
    "fetched https://www.boa.gov.vn/vi/timkiem/tochuc/9901": (
        "fetched https://www.boa.gov.vn/vi/cong-ty-co-phan-dich-vu-khoa-hoc-cong-nghe-chan-nam"
    ),
    "fetched https://www.boa.gov.vn/vi/timkiem/phamvi/thuc-pham\n": (
        "fetched https://www.boa.gov.vn/vi/cong-ty-tnhh-eurofins-sac-ky-hai-dang\n"
    ),
    "fetched https://www.boa.gov.vn/en/search/scope/environment": (
        "fetched https://www.boa.gov.vn/vi/cong-ty-tnhh-moi-truong-khoa-hoc-cong-nghe-giang-son"
    ),
    "skipped https://www.boa.gov.vn/vi/timkiem/phamvi/thuc-pham/huong-dan.doc: content type application/msword": (
        "skipped https://www.boa.gov.vn/sites/default/files/logo_1-1_0.png: content type image/png"
    ),
    "failed https://www.boa.gov.vn/vi/timkiem/tochuc/9901/pham-vi.pdf": (
        "failed https://www.boa.gov.vn/sites/default/files/2025-11/677lmr092025.pdf"
    ),
    "fetched https://www.boa.gov.vn/en/search/scope/cosmetics": (
        "fetched https://www.boa.gov.vn/vi/phong-thi-nghiem-vinacontrol-hai-phong-chi-nhanh-cong-ty-co-phan-tap-doan-vinacontrol-hai-phong"
    ),
}
# The data files of those records, in the order the module loads them.
DATA_FILES = (
    "data/base/ir_attachment.xml",
    "data/sol_laboratory/accreditation_certificate.xml",
    "data/sol_onboarding/onboarding_organisation.xml",
    "data/sol_onboarding/onboarding_snapshot.xml",
    "data/sol_onboarding/onboarding_staged_record.xml",
    "data/sol_laboratory/job_item.xml",
)
RUNS = ("demo_onboarding_run_done", "demo_onboarding_run_failed", "demo_onboarding_run_cancelled")


def migrate(cr, _version):
    """Load the reloaded records without updates again, give the certificates their Vietnamese names, drop the
    illustrative pages of the records of real organisations, attach their documents from the private store when the
    install has its settings, attach the text of QCVN 01-1:2024/BYT, and name the real pages in the demo runs' logs."""
    names = [*CERTIFICATES, *OTHERS]
    cr.execute("SELECT name FROM ir_model_data WHERE module = 'sol_demo' AND name = ANY(%s) AND NOT noupdate", [names])
    reloaded = {name for (name,) in cr.fetchall()}
    env = api.Environment(cr, SUPERUSER_ID, {})
    for path in DATA_FILES:
        _load_again(env, path, reloaded)
    reload_vietnamese(
        cr,
        "sol_demo",
        [(MODEL_ACCREDITATION_CERTIFICATE, name) for name in CERTIFICATES if name in reloaded],
    )
    cr.execute("UPDATE ir_model_data SET noupdate = TRUE WHERE module = 'sol_demo' AND name = ANY(%s)", [names])

    # The tax ID the made-up organisation had is not the real laboratory's.
    organisation = reference_as(
        env[MODEL_ONBOARDING_ORGANISATION], "sol_demo.demo_onboarding_organisation_chan_nam", raise_if_not_found=False
    )
    if organisation and organisation.tax_id == "0109990123":
        organisation.tax_id = False
    certificates = env[MODEL_ACCREDITATION_CERTIFICATE]
    for name, pages in ILLUSTRATIVE_PAGES.items():
        certificate = reference_as(certificates, f"sol_demo.{name}", raise_if_not_found=False)
        if (
            certificate
            and certificate.document_file
            and hashlib.sha256(certificate.document_file.content).hexdigest() in pages
        ):
            certificate.write({"document_file": False, "document_filename": False})
    seed_method_texts(env)
    regulation = reference_as(
        env[MODEL_REGULATION], "sol_demo.demo_regulation_qcvn_01_1_2024", raise_if_not_found=False
    )
    if regulation and regulation.document_missing:
        with file_open("sol_demo/static/legal_records/demo_regulation_qcvn_01_1_2024.pdf", "rb") as file:
            name = "regulation_qcvn_01_1_2024.pdf"
            regulation.write({"document_file": BinaryBytes(file.read(), filename=name), "document_filename": name})
    for name in RUNS:
        run = reference_as(env[MODEL_ONBOARDING_RUN], f"sol_demo.{name}", raise_if_not_found=False)
        if not run or not run.log:
            continue
        log = run.log
        for old, new in LOG_ADDRESSES.items():
            log = log.replace(old, new)
        if log != run.log:
            run.log = log


def _load_again(env, path, names):
    """Load the records of a data file that are named, as a fresh install loads them; an upgrade skips them."""
    with file_open(f"sol_demo/{path}", "rb") as file:
        tree = etree.parse(file)
    records = [record for record in tree.iter("record") if record.get("id") in names]
    if not records:
        return
    data = etree.Element("data", noupdate="1")
    data.extend(records)
    document = etree.Element("odoo")
    document.append(data)
    stream = io.BytesIO(etree.tostring(document))
    stream.name = f"sol_demo/{path}"
    convert_xml_import(env, "sol_demo", stream, mode="init", noupdate=True)
