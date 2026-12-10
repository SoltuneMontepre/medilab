import logging

from odoo import api
from odoo.api import SUPERUSER_ID

from odoo.addons.sol_demo.demo_draft_result_files import seed_draft_result_files
from odoo.addons.sol_demo.demo_outsourcing_showcase import seed_outsourcing_showcase
from odoo.addons.sol_demo.demo_subcontractor_upload import seed_subcontractor_upload

_logger = logging.getLogger(__name__)


def migrate(cr, _version):
    # The test request that shows each rule of Send to Subcontractor, the files of its draft result and the file the
    # subcontractor uploaded on the portal came after an older demo database was created. Each is seeded in its own
    # savepoint: one the database refuses, as people changed the records it builds on, is logged and skipped.
    env = api.Environment(cr, SUPERUSER_ID, {})
    for seed in (seed_outsourcing_showcase, seed_draft_result_files, seed_subcontractor_upload):
        try:
            with cr.savepoint():
                seed(env)
        except Exception:
            _logger.warning("The demo data of %s was skipped.", seed.__name__, exc_info=True)
