from odoo import fields
from odoo.fields import Command

from odoo.addons.sol_commerce.constants.models import (
    MODEL_ACCOUNT_MOVE,
    MODEL_ACCOUNT_PAYMENT,
    MODEL_PRODUCT_TEMPLATE,
    MODEL_SALE_ORDER,
)
from odoo.addons.sol_commerce.constants.orders import STATUS_CANCELLED, STATUS_COMPLETED, STATUS_CONFIRMED
from odoo.addons.sol_commerce.constants.tasks import AUTO_POST_CONTEXT
from odoo.addons.sol_commerce.constants.xml_ids import ALL_ORDERS_GROUP
from odoo.addons.sol_laboratory.constants.models import MODEL_CUSTOMER, MODEL_TEST_REPORT, MODEL_TEST_REQUEST
from odoo.addons.sol_laboratory.services.record_id import persisted_id

# The status of the order a demo test request came from, by the request's status.
REQUEST_ORDER_STATUS = {"reported": STATUS_COMPLETED, "delivered": STATUS_COMPLETED, "cancelled": STATUS_CANCELLED}


def seed_orders(env):
    if env.ref("sol_demo.demo_sale_order_draft", raise_if_not_found=False):
        return
    env.ref("sol_demo.demo_res_users_head_of_sales").write(
        {"group_ids": [Command.link(persisted_id(env.ref(ALL_ORDERS_GROUP)))]}
    )
    company = env.ref("sol_demo.demo_res_partner_nuoc_sach")
    hoa = env.ref("sol_demo.demo_res_partner_hoa")
    khoa = env.ref("sol_demo.demo_res_partner_khoa")
    lan = env.ref("sol_demo.demo_res_partner_lan")
    thao = env.ref("sol_demo.demo_res_partner_thao")
    minh = env.ref("sol_demo.demo_res_partner_minh")
    sales = env.ref("sol_demo.demo_res_users_sales")
    customer = env.ref("sol_demo.demo_res_users_customer")
    lead = _product(env, "parameter_id", env.ref("sol_demo.demo_parameter_price_lead").parameter_id.id)
    package = _product(env, "service_package_id", env.ref("sol_demo.demo_service_package_bottled_water_basic").id)
    orders = env[MODEL_SALE_ORDER]

    draft = _order(orders, lan, company, "draft", lead, quantity=2)
    submitted = _order(orders, khoa, company, "submitted", package, submitted_at="2026-03-01 08:00:00")
    claimed = _order(orders, hoa, company, "claimed", lead, user_id=sales.id, claimed_at=fields.Datetime.now())
    confirmed = _order(
        orders,
        hoa,
        company,
        "confirmed",
        lead,
        user_id=sales.id,
        committed_date="2026-04-15",
    )
    declined_order = _order(orders, hoa, company, "confirmed", package, user_id=sales.id)
    accepted_order = _order(orders, hoa, company, "confirmed", lead, user_id=sales.id)
    completed = _order(orders, hoa, company, "completed", lead, quantity=2, user_id=sales.id)
    # The business later removes the contact of this order; the order keeps it.
    completed_unrated = _order(orders, thao, company, "completed", package, user_id=sales.id)
    env[MODEL_CUSTOMER].search([("partner_id", "=", company.id)]).remove_contact(thao)
    behalf = (
        orders.with_user(sales)
        .with_context(medilab_sales_order=True)
        .create(
            {
                "partner_id": minh.id,
                "customer_id": minh.id,
                "order_line": [_line(lead, 1)],
            }
        )
    )
    reorder = completed.sudo().action_reorder()
    open_request = confirmed.with_user(customer).action_request_cancellation(
        "We sent the wrong sample and need to stop this order."
    )
    declined = declined_order.with_user(customer).action_request_cancellation("The production lot was cancelled.")
    declined.with_user(sales).write({"reply": "The samples are already in testing, so the order continues."})
    declined.with_user(sales).action_decline()
    accepted = accepted_order.with_user(customer).action_request_cancellation("The customer no longer needs the tests.")
    accepted.with_user(sales).action_accept()

    for xml_id, record in (
        ("demo_sale_order_draft", draft),
        ("demo_sale_order_submitted", submitted),
        ("demo_sale_order_claimed", claimed),
        ("demo_sale_order_confirmed", confirmed),
        ("demo_sale_order_declined", declined_order),
        ("demo_sale_order_completed", completed),
        ("demo_sale_order_completed_unrated", completed_unrated),
        ("demo_sale_order_sales", behalf),
        ("demo_sale_order_reorder", reorder),
        ("demo_cancellation_request_open", open_request),
        ("demo_cancellation_request_declined", declined),
        ("demo_cancellation_request_accepted", accepted),
    ):
        _xml_id(env, xml_id, record)


def seed_request_orders(env, requests=None):
    """Give every demo test request the order sales confirmed it from, for the tested parameters: completed once its
    report is issued, cancelled with the request, confirmed otherwise. Given requests, only those get their order, so
    an upgrade leaves the requests people created since the installation as they are."""
    orders = env[MODEL_SALE_ORDER]
    taken = orders.search([("test_request_id", "!=", False)]).test_request_id
    sales = env.ref("sol_demo.demo_res_users_sales")
    lead = _product(env, "parameter_id", env.ref("sol_demo.demo_test_parameter_lead").id)
    domain = [("id", "not in", taken.ids)]
    if requests is not None:
        domain.append(("id", "in", requests.ids))
    for request in env[MODEL_TEST_REQUEST].search(domain, order="id"):
        products = [
            _product(env, "parameter_id", parameter.id) for parameter in request.sample_ids.test_ids.parameter_id
        ]
        customer = request.customer_id.partner_id
        orders.create(
            {
                "partner_id": customer.id,
                "customer_id": customer.id,
                "source": "sales",
                "order_status": REQUEST_ORDER_STATUS.get(request.status, STATUS_CONFIRMED),
                "user_id": sales.id,
                "order_line": [_line(product, 1) for product in products if product] or [_line(lead, 1)],
                "committed_date": request.committed_date,
                "confirmed_at": request.create_date,
                "test_request_id": request.id,
            }
        )


def seed_order_payments(env):
    """Pay in full the orders seeded straight into confirmed or completed, which skipped the quotation and its
    payments, then the orders whose requests have a report."""
    orders = env[MODEL_SALE_ORDER].search(
        [("order_status", "in", (STATUS_CONFIRMED, STATUS_COMPLETED)), ("quotation_ids", "=", False)]
    )
    for order in orders:
        if order._withholds_report():
            _pay_in_full(env, order)
    seed_report_payments(env)


def seed_report_payments(env):
    """Pay in full the orders whose requests have a report, so each demo report reaches its customer once issued."""
    requests = env[MODEL_TEST_REPORT].search([]).request_id
    for order in env[MODEL_SALE_ORDER].search([("test_request_id", "in", requests.ids)]):
        if order._withholds_report():
            _pay_in_full(env, order)


def _pay_in_full(env, order):
    """Pay what the order still owes, as the customer did before its report was released: the open balance request,
    or for an order without one, an invoice of the whole order."""
    request = order.payment_request_id
    if request.kind == "balance" and request.state == "open" and request.remaining_amount:
        env[MODEL_ACCOUNT_PAYMENT]._create_request_payment(request, request.remaining_amount, "cash").action_post()
        return
    if order.payment_status != "not_paid":
        return
    invoice = (
        env[MODEL_ACCOUNT_MOVE]
        .with_context(**{AUTO_POST_CONTEXT: True})
        .create(
            {
                "move_type": "out_invoice",
                "invoice_kind": "final",
                "partner_id": order.customer_id.id,
                "order_id": order.id,
                "invoice_line_ids": [
                    Command.create(
                        {
                            "product_id": line.product_id.id,
                            "quantity": line.product_uom_qty,
                            "price_unit": line.price_unit,
                            "tax_ids": [Command.set(line.tax_ids.ids)],
                            "sale_line_ids": [Command.set(line.ids)],
                        }
                    )
                    for line in order.order_line
                ],
            }
        )
    )
    invoice.action_post()
    env["account.payment.register"].with_context(active_model=invoice._name, active_ids=invoice.ids).create(
        {}
    ).action_create_payments()


def _product(env, field_name, owner_id):
    return env[MODEL_PRODUCT_TEMPLATE].search([(field_name, "=", owner_id)], limit=1)


def _line(product, quantity):
    return Command.create({"product_id": product.product_variant_ids.id, "product_uom_qty": quantity})


def _order(orders, contact, customer, status, product, quantity=1, **extra):
    return orders.create(
        {
            "partner_id": contact.id,
            "customer_id": customer.id,
            "source": "portal",
            "order_status": status,
            "user_id": False,
            "order_line": [_line(product, quantity)],
            **extra,
        }
    )


def _xml_id(env, name, record):
    env["ir.model.data"]._update_xmlids([{"xml_id": f"sol_demo.{name}", "record": record, "noupdate": True}])
