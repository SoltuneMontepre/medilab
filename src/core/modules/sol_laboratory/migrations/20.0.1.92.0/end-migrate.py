from odoo import api
from odoo.api import SUPERUSER_ID

from odoo.addons.sol_laboratory.constants.models import MODEL_TEST_REPORT


def migrate(cr, _version):
    # A report sent before Sales started deliveries had its delivery started when it was sent, so revoking it returns
    # a started delivery.
    cr.execute(
        """
        UPDATE medilab_test_report
           SET delivery_started_at = COALESCE(delivered_at, issued_at), delivery_started_by_id = delivered_by_id
         WHERE status = 'delivered' AND delivery_started_at IS NULL
        """
    )
    # Reports issued and not sent still wait for theirs: each gets its task to start it, without a notice for an issue
    # already announced. It runs once every module is loaded, so E-commerce gives the task to the order's salesperson,
    # and once the translations are loaded, so the task takes the type's Vietnamese name.
    env = api.Environment(cr, SUPERUSER_ID, {})
    for report in env[MODEL_TEST_REPORT].search([("status", "=", "issued"), ("delivery_started_at", "=", False)]):
        report._create_delivery_task(notify=False)
