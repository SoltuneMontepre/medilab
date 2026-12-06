from odoo import api
from odoo.api import SUPERUSER_ID
from odoo.fields import Domain
from odoo.tools.sql import table_exists

from odoo.addons.sol_laboratory.constants.models import MODEL_HANDOVER_RECORD_SAMPLE


def migrate(cr, _version):
    # A sample expects one physical sample for each of its sampling groups, and demo samples now have the expected
    # sampling an order keeps. A signed handover line keeps what the customer signed. A draft line counts its expected
    # samples again with its differences; it keeps the actual count staff entered, and one left at the expected samples
    # follows them.
    if table_exists(cr, "sol_demo_handover_line_counts"):
        cr.execute(
            """
            UPDATE medilab_handover_record_sample line
               SET expected_count = kept.expected_count,
                   actual_count = kept.actual_count,
                   extra_count = kept.extra_count,
                   missing_count = kept.missing_count
              FROM sol_demo_handover_line_counts kept
             WHERE kept.id = line.id
            """
        )
        cr.execute("DROP TABLE sol_demo_handover_line_counts")
    env = api.Environment(cr, SUPERUSER_ID, {})
    env.invalidate_all()
    lines = env[MODEL_HANDOVER_RECORD_SAMPLE]
    drafts = lines.search(Domain("record_id.status", "=", "draft"))
    entered = drafts.filtered(lambda line: line.actual_count != (line.expected_count or 1))
    with env.protecting([lines._fields["actual_count"]], entered):
        env.add_to_compute(lines._fields["expected_count"], drafts)
        env.add_to_compute(lines._fields["actual_count"], drafts - entered)
        env.add_to_compute(lines._fields["extra_count"], drafts)
        env.add_to_compute(lines._fields["missing_count"], drafts)
        env.flush_all()
