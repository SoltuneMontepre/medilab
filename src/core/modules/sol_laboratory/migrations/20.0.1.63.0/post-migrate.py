from odoo import api
from odoo.api import SUPERUSER_ID

# The job that held draft dispatches when a subcontractor's accreditation lapsed stops for good, since the
# subcontractor's contract governs outsourcing instead; the job stays with its runs, which the audit trail records.
CRON = "sol_laboratory.ir_cron_subcontract_dispatches_accreditation_lapsed"
EVENT = "sol_laboratory.event_subcontract_dispatch_accreditation_lapsed"


def migrate(cr, _version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    cron = env.ref(CRON, raise_if_not_found=False)
    if cron:
        cron.write({"active": False})
    event = env.ref(EVENT, raise_if_not_found=False)
    if event:
        event.unlink()
