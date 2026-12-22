from odoo import api
from odoo.api import SUPERUSER_ID

from odoo.addons.sol_commerce.constants.models import (
    MODEL_ACCOUNT_PAYMENT,
    MODEL_CANCELLATION_REQUEST,
    MODEL_SALE_ORDER,
    MODEL_SUPPORT_REQUEST,
)
from odoo.addons.sol_commerce.constants.orders import REQUESTED, STATUS_CANCELLED, STATUS_COMPLETED
from odoo.addons.sol_commerce.constants.support import SUPPORT_OPEN
from odoo.addons.sol_commerce.constants.tasks import QUOTATION_APPROVAL_ACTION
from odoo.addons.sol_commerce.constants.xml_ids import CANCELLATION_TASK_TYPE
from odoo.addons.sol_laboratory.constants.models import MODEL_CUSTOMER, MODEL_TASK


def migrate(cr, _version):
    # Waiting steps that had no task get one now, and tasks nothing could finish are settled, without a notice, once
    # the translations are loaded, so each task takes its type's Vietnamese name.
    env = api.Environment(cr, SUPERUSER_ID, {"install_mode": True})
    cancellation = env.ref(CANCELLATION_TASK_TYPE, raise_if_not_found=False)
    if cancellation and not cancellation.deadline_hours:
        cancellation.deadline_hours = 24
    env[MODEL_SUPPORT_REQUEST].search(
        [("status", "=", SUPPORT_OPEN), ("handled_by_id", "=", False)]
    )._create_waiting_task()
    env[MODEL_CUSTOMER].search([("duplicate_of_id", "!=", False)])._create_duplicate_review_task()
    payments = env[MODEL_ACCOUNT_PAYMENT]
    payments.search([("state", "=", "draft"), ("collection_review", "!=", False)])._create_review_task()
    payments._follow_up_rejected_payments()
    orders = env[MODEL_SALE_ORDER]
    orders.search([("on_credit", "=", True), ("state", "=", "sale")])._create_final_invoice_task()
    orders.search([("state", "=", "draft"), ("user_id", "!=", False)])._create_revision_task()
    orders.search([("state", "=", "sent")])._create_follow_up_task()
    waiting = env[MODEL_CANCELLATION_REQUEST].search([("status", "=", REQUESTED)]).order_id
    requests = env[MODEL_CANCELLATION_REQUEST]
    requests._settle_for_cancelled_orders(waiting.filtered(lambda order: order.order_status == STATUS_CANCELLED))
    requests._settle_for_completed_orders(
        waiting.filtered(lambda order: order.order_status == STATUS_COMPLETED), notify=False
    )
    tasks = env[MODEL_TASK]
    approvals = tasks.search(tasks._system_tasks_domain(MODEL_SALE_ORDER, QUOTATION_APPROVAL_ACTION))
    sent = orders.browse(approvals.mapped("document_id")).exists().filtered(lambda order: order.state != "draft")
    tasks._cancel_for_document(sent, QUOTATION_APPROVAL_ACTION)
