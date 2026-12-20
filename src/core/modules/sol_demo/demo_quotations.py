from datetime import timedelta

from odoo import fields
from odoo.fields import Command

from .demo_orders import _product, _xml_id
from odoo.addons.sol_commerce.constants.models import (
    MODEL_ACCOUNT_PAYMENT,
    MODEL_ORDER_SAMPLE,
    MODEL_QUOTATION,
    MODEL_SALE_ORDER,
)
from odoo.addons.sol_laboratory.constants.models import MODEL_TEST_REQUEST
from odoo.addons.sol_laboratory.services.record_id import persisted_ids

DISCOUNT_WIZARD = "sale.order.discount"
SALES = "sol_demo.demo_res_users_sales"
LEAD_PRICE = "sol_demo.demo_parameter_price_lead"
CADMIUM_PRICE = "sol_demo.demo_parameter_price_cadmium"
# The customer's name and physical state of the sample of a demo order, by sample type: lead and pH are tested on
# domestic water, the bottled water packages on a bottled drinking water.
ORDER_SAMPLES = {
    "domestic_water": ("Nước máy sau bể chứa, điểm lấy BC-25", "liquid"),
    "bottled_water": ("Nước tinh khiết Aquafina 500 mL, lô 2501", "liquid"),
    "cabbage": ("Bắp cải VinEco 1 kg, lô 2502", "solid"),
}


def seed_quotations(env):
    if env.ref("sol_demo.demo_sale_order_quotation_draft", raise_if_not_found=False):
        return
    sales = env.ref(SALES)
    head = env.ref("sol_demo.demo_res_users_head_of_sales")
    vat8 = _sales_tax(env, 8)
    vat10 = _sales_tax(env, 10)
    lead = _product(env, "parameter_id", env.ref(LEAD_PRICE).parameter_id.id)
    package = _product(env, "service_package_id", env.ref("sol_demo.demo_service_package_bottled_water_basic").id)

    draft = _quotable_order(env, lead, vat10)
    sent = _quotable_order(env, package, vat10, discount=10, sample_type="bottled_water")
    accepted = _quotable_order(env, lead, vat8, quantity=2, advance_method="bank_transfer", advance_mode="full")
    declined = _quotable_order(env, lead, vat10)
    expired = _quotable_order(env, lead, vat8)
    revised = _credit_order(env, lead, vat10, quantity=3)
    for order in (sent, accepted, declined, expired):
        _as(order, sales).action_send_quotation()
    _pay_current_request(env, accepted)
    declined._latest_quotation().action_decline("The price is above our budget this quarter.")
    expired.payment_deadline = fields.Datetime.now() - timedelta(days=1)
    env[MODEL_QUOTATION]._flag_expired()
    _as(revised, head).action_send_quotation()
    revised.with_user(sales).action_revise_quotation()
    env[DISCOUNT_WIZARD].create(
        {"sale_order_id": revised.id, "discount_type": "so_discount", "discount_percentage": 0.05}
    ).action_apply_discount()
    _as(revised, head).action_send_quotation()

    confirmed = _confirmed_order(env, package, vat8, sales, head, sample_type="bottled_water")

    for xml_id, record in (
        ("demo_sale_order_quotation_draft", draft),
        ("demo_sale_order_quotation_sent", sent),
        ("demo_sale_order_quotation_accepted", accepted),
        ("demo_sale_order_quotation_declined", declined),
        ("demo_sale_order_quotation_expired", expired),
        ("demo_sale_order_quotation_revised", revised),
        ("demo_sale_order_quotation_confirmed", confirmed),
    ):
        _xml_id(env, xml_id, record)


def seed_selected_ways(env):
    """An order with Lead on its own on cabbage and the domestic water heavy metals package, where Lead and the
    package's cadmium are tested by another way than their default, sent, then revised and sent again with those
    ways."""
    if env.ref("sol_demo.demo_sale_order_quotation_ways", raise_if_not_found=False):
        return
    sales = env.ref(SALES)
    lead = _product(env, "parameter_id", env.ref(LEAD_PRICE).parameter_id.id)
    package = _product(env, "service_package_id", env.ref("sol_demo.demo_service_package_heavy_metals_water").id)
    order = _quotable_order(
        env, lead, _sales_tax(env, 10), advance_method="bank_transfer", advance_mode="full", sample_type="cabbage"
    )
    order.write({"order_line": [Command.create({"product_id": package.product_variant_ids.id, "product_uom_qty": 1})]})
    lines = order._catalog_lines()
    lines.filtered(lambda line: not line.sample_id).sample_id = _order_sample(env, order, "domestic_water")
    single = lines.filtered(lambda line: line.product_id.product_tmpl_id == lead)
    part = next((part for part in lines.linked_line_ids if _other_way(part)), None)
    for line in (single, part):
        if line and _other_way(line):
            line.parameter_method_id = _other_way(line)
    _as(order, sales).action_send_quotation()
    _as(order, sales).action_revise_quotation()
    _as(order, sales).action_send_quotation()
    _xml_id(env, "demo_sale_order_quotation_ways", order)


def seed_sampling(env):
    """Two orders of Cadmium twice and the bottled water microbiology package three times on bottled water: 3
    samples, Cadmium tested on the first two and the package on all three. One is sent; the other was accepted and
    confirmed, so its test request expects the samples."""
    if env.ref("sol_demo.demo_sale_order_quotation_sampling", raise_if_not_found=False):
        return
    sales = env.ref(SALES)
    head = env.ref("sol_demo.demo_res_users_head_of_sales")
    cadmium = _product(env, "parameter_id", env.ref(CADMIUM_PRICE).parameter_id.id)
    package = _product(
        env, "service_package_id", env.ref("sol_demo.demo_service_package_bottled_water_microbiology").id
    )
    orders = []
    for _name in ("sent", "confirmed"):
        order = _credit_order(env, cadmium, _sales_tax(env, 10), quantity=2, sample_type="bottled_water")
        order.write(
            {"order_line": [Command.create({"product_id": package.product_variant_ids.id, "product_uom_qty": 3})]}
        )
        order._catalog_lines().filtered(lambda line: not line.sample_id).sample_id = order.sample_ids[:1]
        _as(order, head).action_send_quotation()
        orders.append(order)
    orders[1]._latest_quotation()._accept()
    orders[1].with_user(sales).action_confirm_order()
    _xml_id(env, "demo_sale_order_quotation_sampling", orders[0])
    _xml_id(env, "demo_sale_order_quotation_sampling_confirmed", orders[1])


def seed_dates(env):
    """Quotations whose requested date the standard turnaround meets, whose committed date is later than the requested
    one, and whose priority request Sales accepted or declined."""
    if env.ref("sol_demo.demo_sale_order_dates_feasible", raise_if_not_found=False):
        return
    sales = env.ref(SALES)
    lead = _product(env, "parameter_id", env.ref(LEAD_PRICE).parameter_id.id)
    tax = _sales_tax(env, 10)
    today = fields.Date.today()
    orders = {}
    for name in ("feasible", "later", "priority_accepted", "priority_declined"):
        orders[name] = _quotable_order(env, lead, tax, advance_method="bank_transfer", advance_mode="full")
    orders["feasible"].requested_date = today + timedelta(days=30)
    later = orders["later"]
    later.write({"requested_date": today + timedelta(days=1)})
    # A date earlier than the standard return date is a priority request; Sales declines it and promises the earliest
    # date, counted from the expected pickup.
    _as(later, sales).action_decline_priority()
    later.committed_date = later._earliest_return_date()
    accepted = orders["priority_accepted"]
    requests = env[MODEL_TEST_REQUEST]
    # Picked up in 3 working days, results 1 working day after the turnaround from today are earlier than the
    # standard return date, and leave time to pay the advance.
    priority_date = requests._date_after_working_days(today, accepted.turnaround_days + 1)
    # The demo has no free slots to check, so the accepted request is written as Sales would leave it.
    accepted.write(
        {
            "expected_collection_date": requests._date_after_working_days(today, 3),
            "requested_date": priority_date,
            "priority_request": "accepted",
            "committed_date": priority_date,
        }
    )
    declined = orders["priority_declined"]
    declined.write({"requested_date": today + timedelta(days=1), "priority_request": "requested"})
    _as(declined, sales).action_decline_priority()
    for name, order in orders.items():
        _as(order, sales).action_send_quotation()
        _xml_id(env, f"demo_sale_order_dates_{name}", order)


def seed_request_details(env):
    """Two quotations whose report names Sao Mai, the customer's client, while the invoice stays with the customer, with
    a purpose, a return of untested material and two printed copies: one sent, the other accepted and confirmed, so its
    test request carries the details."""
    if env.ref("sol_demo.demo_sale_order_request_details", raise_if_not_found=False):
        return
    sales = env.ref(SALES)
    head = env.ref("sol_demo.demo_res_users_head_of_sales")
    lead = _product(env, "parameter_id", env.ref(LEAD_PRICE).parameter_id.id)
    orders = []
    for _name in ("sent", "confirmed"):
        order = _credit_order(env, lead, _sales_tax(env, 10))
        order.sample_ids.write(
            {
                "name_vi": "Nước máy sau bể chứa, điểm lấy BC-30",
                "name_en": "Tap water after the storage tank, sampling point BC-30",
            }
        )
        order.sample_ids.write({"amount_vi": "2 chai 500 mL", "amount_en": "2 bottles of 500 mL"})
        _as(order, head).with_context(medilab_quotation_dialog=True).action_send_quotation()
        order.report_party_id.write(
            {
                "name": "Công ty TNHH Thực phẩm Sao Mai",
                "address": "45 Lê Lợi, Phường Bến Nghé, Quận 1, TP. Hồ Chí Minh",
                "vat": "0315678901",
                "contact_name": "Đặng Thị Lan",
                "phone": "028 3822 4567",
                "email": "lan.dang@saomai.example",
            }
        )
        order.write(
            {
                "purpose": "Kiểm tra chất lượng nước sạch định kỳ",
                "return_untested": True,
                "return_note": "Trả phần mẫu còn lại khi nhận phiếu kết quả.",
                "report_language": "bilingual",
                "delivery_method": "post",
                "delivery_address": "45 Lê Lợi, Phường Bến Nghé, Quận 1, TP. Hồ Chí Minh",
                "printed_copies": 2,
                "customer_note": "Giữ chai thẳng đứng khi vận chuyển.",
            }
        )
        _as(order, head).action_send_quotation()
        orders.append(order)
    orders[1]._latest_quotation()._accept()
    orders[1].with_user(sales).action_confirm_order()
    _xml_id(env, "demo_sale_order_request_details", orders[0])
    _xml_id(env, "demo_sale_order_request_details_confirmed", orders[1])


def _other_way(line):
    """A way of testing offered for the line's parameter other than the one it has, or empty."""
    return (line._offered_ways() - line.parameter_method_id)[:1]


def _as(order, user):
    """The order as the user works on it, in the user's language as in their session."""
    return order.with_user(user).with_context(lang=user.lang)


def _sales_tax(env, rate):
    """The company's sales VAT of the rate; the chart of accounts may not have it, so it is added to a tax group."""
    taxes = env["account.tax"]
    company = env.company
    country = company.account_fiscal_country_id
    domain = [
        ("company_id", "=", company.id),
        ("country_id", "=", country.id),
        ("type_tax_use", "=", "sale"),
        ("amount_type", "=", "percent"),
        ("amount", "=", rate),
    ]
    tax = taxes.search(domain, limit=1)
    if tax:
        return tax
    groups = env["account.tax.group"]
    group = groups.search(
        [
            ("country_id", "=", country.id),
            ("company_id", "=", company.id),
        ],
        limit=1,
    )
    if not group:
        group = groups.create(
            {
                "name": "VAT",
                "country_id": country.id,
                "company_id": company.id,
            }
        )
    return taxes.create(
        {
            "name": f"VAT {rate}%",
            "amount": rate,
            "amount_type": "percent",
            "type_tax_use": "sale",
            "country_id": country.id,
            "company_id": company.id,
            "tax_group_id": group.id,
        }
    )


def _quotable_order(
    env,
    product,
    tax,
    quantity=1,
    discount=0.0,
    advance_method="online",
    advance_mode="percentage",
    advance_value=30,
    salesperson=None,
    partner=None,
    company=None,
    sample_type="domestic_water",
):
    """A claimed order of the salesperson, the first demo one by default, whose items are all tested on one sample of
    the sample type picked up at the customer's address in 3 working days."""
    customer = company or env.ref("sol_demo.demo_res_partner_nuoc_sach")
    order = env[MODEL_SALE_ORDER].create(
        {
            "partner_id": (partner or env.ref("sol_demo.demo_res_partner_hoa")).id,
            "customer_id": customer.id,
            "collection_method": "pickup",
            "collection_address": customer._display_address(without_name=True) or customer.name,
            "expected_collection_date": env[MODEL_TEST_REQUEST]._date_after_working_days(fields.Date.today(), 3),
            "source": "portal",
            "order_status": "claimed",
            "user_id": (salesperson or env.ref(SALES)).id,
            "advance_method": advance_method,
            "advance_mode": advance_mode,
            "advance_value": advance_value,
            "order_line": [Command.create({"product_id": product.product_variant_ids.id, "product_uom_qty": quantity})],
        }
    )
    line = order._catalog_lines()
    line.write({"tax_ids": [Command.set(persisted_ids(tax))], "discount": discount})
    line.sample_id = _order_sample(env, order, sample_type)
    return order


def _order_sample(env, order, sample_type):
    """A sample of the order of the sample type, given by the end of its xml id, named as the customer names it."""
    name, physical_state = ORDER_SAMPLES[sample_type]
    return env[MODEL_ORDER_SAMPLE].create(
        {
            "order_id": order.id,
            "customer_sample_name": name,
            "sample_type_id": env.ref(f"sol_demo.demo_sample_type_{sample_type}").id,
            "physical_state": physical_state,
        }
    )


def _credit_order(env, product, tax, **values):
    """A quotable order without an advance of An Phú, the customer allowed to order on credit."""
    credit = env.ref("sol_demo.demo_res_partner_an_phu")
    return _quotable_order(env, product, tax, advance_method="none", partner=credit, company=credit, **values)


def _confirmed_order(env, product, tax, sales, head, **values):
    """An order the Head of Sales quoted without an advance, the customer accepted and sales confirmed."""
    order = _credit_order(env, product, tax, **values)
    _as(order, head).action_send_quotation()
    order._latest_quotation()._accept()
    order.with_user(sales).action_confirm_order()
    return order


def _pay_current_request(env, order):
    request = order.payment_request_id
    env[MODEL_ACCOUNT_PAYMENT]._create_request_payment(request, request.remaining_amount, "bank_transfer").action_post()
