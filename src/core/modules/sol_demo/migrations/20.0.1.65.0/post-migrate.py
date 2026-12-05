from odoo import SUPERUSER_ID, api
from odoo.tools import file_open
from odoo.tools.binary import BinaryBytes

# The regulation each demo package follows.
PACKAGE_REGULATIONS = {
    "demo_service_package_bottled_water_basic": "demo_regulation_qcvn_6_1",
    "demo_service_package_bottled_water_microbiology": "demo_regulation_qcvn_6_1",
    "demo_service_package_heavy_metals_water": "demo_regulation_qcvn_01_1",
}
# The demo legal records that keep a PDF.
LEGAL_RECORDS = (
    "demo_regulation_qcvn_6_1",
    "demo_regulation_qcvn_8_2",
    "demo_regulation_qcvn_01_1",
    "demo_regulation_qcvn_08",
    "demo_quality_registration_valid",
    "demo_quality_registration_expired",
    "demo_accreditation_certificate_valid",
    "demo_accreditation_certificate_expired",
)


def migrate(cr, _version):
    """Give a database seeded earlier what its demo records lacked: the regulation each demo package follows and the
    PDF of each demo legal record."""
    env = api.Environment(cr, SUPERUSER_ID, {})
    for package_id, regulation_id in PACKAGE_REGULATIONS.items():
        package = env.ref(f"sol_demo.{package_id}", raise_if_not_found=False)
        regulation = env.ref(f"sol_demo.{regulation_id}", raise_if_not_found=False)
        if package and regulation and package.regulation_id != regulation:
            package.regulation_id = regulation
    for record_id in LEGAL_RECORDS:
        record = env.ref(f"sol_demo.{record_id}", raise_if_not_found=False)
        if record and record.document_missing:
            with file_open(f"sol_demo/static/legal_records/{record_id}.pdf", "rb") as file:
                name = f"{record_id.removeprefix('demo_')}.pdf"
                record.write({"document_file": BinaryBytes(file.read(), filename=name), "document_filename": name})
