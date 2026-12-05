from odoo import api
from odoo.api import SUPERUSER_ID
from odoo.exceptions import ValidationError
from odoo.tools import file_open
from odoo.tools.binary import BinaryBytes

from odoo.addons.sol_commerce.constants.models import MODEL_SERVICE_PACKAGE
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_ACCREDITATION_CERTIFICATE,
    MODEL_QUALITY_REGISTRATION,
    MODEL_REGULATION,
)
from odoo.addons.sol_laboratory.services.model_lookup import reference_as

# The regulation each demo package follows.
PACKAGE_REGULATIONS = {
    "demo_service_package_bottled_water_basic": "demo_regulation_qcvn_6_1",
    "demo_service_package_bottled_water_microbiology": "demo_regulation_qcvn_6_1",
    "demo_service_package_heavy_metals_water": "demo_regulation_qcvn_01_1",
}
# The demo regulations, quality registrations and accreditation certificates that keep a PDF.
REGULATIONS = (
    "demo_regulation_qcvn_6_1",
    "demo_regulation_qcvn_8_2",
    "demo_regulation_qcvn_01_1",
    "demo_regulation_qcvn_08",
)
QUALITY_REGISTRATIONS = ("demo_quality_registration_valid", "demo_quality_registration_expired")
CERTIFICATES = ("demo_accreditation_certificate_valid", "demo_accreditation_certificate_expired")


def migrate(cr, _version):
    """Give a database seeded earlier what its demo records lacked: the regulation each demo package follows, unless
    the package was changed so that regulation can no longer hold it, and the PDF of each demo legal record."""
    env = api.Environment(cr, SUPERUSER_ID, {})
    for package_id, regulation_id in PACKAGE_REGULATIONS.items():
        package = reference_as(env[MODEL_SERVICE_PACKAGE], f"sol_demo.{package_id}", raise_if_not_found=False)
        regulation = reference_as(env[MODEL_REGULATION], f"sol_demo.{regulation_id}", raise_if_not_found=False)
        if not package or not regulation or package.regulation_id == regulation:
            continue
        try:
            with env.cr.savepoint():
                package.regulation_id = regulation
        except ValidationError:
            package.invalidate_recordset(["regulation_id"])
    for model, record_ids in (
        (env[MODEL_REGULATION], REGULATIONS),
        (env[MODEL_QUALITY_REGISTRATION], QUALITY_REGISTRATIONS),
        (env[MODEL_ACCREDITATION_CERTIFICATE], CERTIFICATES),
    ):
        for record_id in record_ids:
            record = reference_as(model, f"sol_demo.{record_id}", raise_if_not_found=False)
            if record and record.document_missing:
                with file_open(f"sol_demo/static/legal_records/{record_id}.pdf", "rb") as file:
                    name = f"{record_id.removeprefix('demo_')}.pdf"
                    record.write({"document_file": BinaryBytes(file.read(), filename=name), "document_filename": name})
