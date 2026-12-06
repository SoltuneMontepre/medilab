from .demo_orders import _product, _xml_id
from .demo_quotations import LEAD_PRICE, SALES, _confirmed_order, _sales_tax
from odoo.addons.sol_laboratory.constants.models import MODEL_TASK, MODEL_TEST_REQUEST


def seed_failed_collection(env):
    """A confirmed order whose collection sample delivery staff started and recorded as failed, because nobody was at
    the site: its samples are expected again and its salesperson is told to arrange another collection."""
    if env.ref("sol_demo.demo_sale_order_collection_failed", raise_if_not_found=False):
        return
    sales = env.ref(SALES)
    head = env.ref("sol_demo.demo_res_users_head_of_sales")
    staff = env.ref("sol_demo.demo_person_sample_delivery_staff")
    lead = _product(env, "parameter_id", env.ref(LEAD_PRICE).parameter_id.id)
    order = _confirmed_order(env, lead, _sales_tax(env, 8), sales, head)
    order.with_user(sales).action_start_sample_collection()
    task = env[MODEL_TASK].search(
        [("document_model", "=", MODEL_TEST_REQUEST), ("document_id", "=", order.test_request_id.id)], limit=1
    )
    task.write({"assignee_id": staff.id, "status": "assigned"})
    task.with_user(staff.user_id).action_start()
    task.with_user(staff.user_id).action_collection_failed("Nobody was at the site; the gate was locked.")
    _xml_id(env, "demo_sale_order_collection_failed", order)
    _xml_id(env, "demo_task_sample_collection_failed", task)
