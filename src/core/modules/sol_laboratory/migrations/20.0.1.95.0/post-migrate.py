from odoo import api, models
from odoo.api import SUPERUSER_ID
from odoo.tools.sql import column_exists

from odoo.addons.sol_laboratory.constants.models import MODEL_HANDOVER_RECORD_SAMPLE, MODEL_SAMPLE
from odoo.addons.sol_laboratory.constants.xml_ids import OTHER_PACKAGING_TYPE


def migrate(cr, _version):
    # Staff typed the amounts handed over and received, such as "2 bottles of 1 L", and any excess material. The lines
    # recorded at the site keep their counts and the samples that arrived count the physical samples their signed
    # records handed over, or one; both take the packaging type Other, and the typed amounts are dropped. Past the
    # guards of signed records, which a migration is not meant to go through.
    env = api.Environment(cr, SUPERUSER_ID, {})
    other = env.ref(OTHER_PACKAGING_TYPE)
    if column_exists(cr, "medilab_handover_record_sample", "quantity"):
        lines = env[MODEL_HANDOVER_RECORD_SAMPLE].search(
            [("condition", "!=", False), ("packaging_type_id", "=", False)]
        )
        models.BaseModel.write(lines, {"packaging_type_id": other.id})
        cr.execute(
            """
            ALTER TABLE medilab_handover_record_sample
                DROP COLUMN IF EXISTS quantity,
                DROP COLUMN IF EXISTS excess_material
            """
        )
    if column_exists(cr, "medilab_sample", "received_quantity"):
        cr.execute(
            """
            SELECT id FROM medilab_sample
             WHERE NULLIF(TRIM(received_quantity), '') IS NOT NULL AND packaging_type_id IS NULL
            """
        )
        samples = env[MODEL_SAMPLE].browse([sample_id for (sample_id,) in cr.fetchall()])
        for sample in samples:
            count = sum(sample._signed_handover_lines().mapped("actual_count")) or 1
            models.BaseModel.write(sample, {"received_count": count, "packaging_type_id": other.id})
        cr.execute("ALTER TABLE medilab_sample DROP COLUMN IF EXISTS received_quantity")
