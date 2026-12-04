from datetime import timedelta

from odoo import fields

from .demo_dispatches import BOTTLES, HEAD_OF_DEPARTMENT, NORTHERN_WAY, SURFACE_WATER, _received_tests, _send
from .demo_orders import _xml_id
from odoo.addons.sol_commerce.constants.notifications import (
    EVENT_INVOICE_SENT,
    EVENT_ORDER_UPDATED,
    EVENT_QUOTATION_SENT,
    EVENT_RESULT_RELEASED,
)
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_MAIL_MESSAGE,
    MODEL_MAIL_NOTIFICATION,
    MODEL_SUBCONTRACT_DISPATCH,
)
from odoo.addons.sol_laboratory.constants.notifications import EVENT_TEST_REPORT_ISSUED

REJECTED_SAMPLE = ("Nước giếng khoan ấp Phú Lợi",)
REJECTION_REASON = "Mẫu trắng bị nhiễm bẩn, đề nghị đo lại chì và gửi kèm sắc ký đồ."


def seed_portal_bell(env):
    """The bells of demo.subcontractor, with an unread rejection of a result their person entered, and demo.customer,
    with three unread notices and two seen. Their earlier notices are marked read, so the bells show these."""
    if env.ref("sol_demo.demo_mail_message_bell_order", raise_if_not_found=False):
        return
    _seed_subcontractor_bell(env)
    _seed_customer_bell(env)


def _seed_subcontractor_bell(env):
    """A dispatch Phương Bắc received, whose lead result the subcontractor's person entered and the head of department
    rejected."""
    head = env.ref(HEAD_OF_DEPARTMENT)
    person = env.ref("sol_demo.demo_res_users_subcontractor")
    today = fields.Date.today()
    _mark_read(env, person)

    test = _received_tests(env, "nuoc_sach", SURFACE_WATER, "lead", REJECTED_SAMPLE, BOTTLES)
    dispatch = _send(
        head,
        test,
        env.ref(NORTHERN_WAY),
        today - timedelta(days=6),
        today,
        courier_id=env.ref("sol_demo.demo_person_sample_delivery_staff").id,
    )
    dispatch.with_user(head).action_receive()
    result = (
        env[MODEL_SUBCONTRACT_DISPATCH]
        .with_user(person)
        ._portal_dispatches(person, dispatch.id)
        ._portal_enter_result(test.id, "0.048", "")
    )
    result.with_user(head).action_reject(REJECTION_REASON)
    _xml_id(env, "demo_subcontract_dispatch_rejected_result", dispatch)
    _xml_id(env, "demo_test_result_subcontractor_rejected", result)


def _seed_customer_bell(env):
    """Unread notices about an order in testing, an invoice and an issued test report, the invoice's mandatory, and seen
    ones about a quotation and released results."""
    hoa = env.ref("sol_demo.demo_res_partner_hoa")
    _mark_read(env, hoa.user_ids[:1])
    testing = env.ref("sol_demo.demo_sale_order_tracking_testing")
    invoice = env.ref("sol_demo.demo_sale_order_completed").invoice_ids[:1]
    report = env.ref("sol_demo.demo_test_report_by_email")
    quotation = env.ref("sol_demo.demo_sale_order_quotation_sent")
    released = env.ref("sol_demo.demo_sale_order_tracking_released")
    notices = (
        ("quotation", EVENT_QUOTATION_SENT, quotation, quotation.name, f"Quotation {quotation.name} is ready.", True),
        ("released", EVENT_RESULT_RELEASED, released, released.name, f"Results of {released.name} are out.", True),
        ("report", EVENT_TEST_REPORT_ISSUED, report, report.code, f"Test report {report.code} is issued.", False),
        ("invoice", EVENT_INVOICE_SENT, invoice, invoice.name, f"Invoice {invoice.name} is ready.", False),
        ("order", EVENT_ORDER_UPDATED, testing, testing.name, f"Order {testing.name} is being tested.", False),
    )
    for name, code, document, subject, body, seen in notices:
        message = env[MODEL_MAIL_MESSAGE].raise_event(
            code, document, f"demo:bell:{name}", body, subject=subject, partners=hoa
        )
        if seen:
            message.notification_ids.filtered(lambda item: item.res_partner_id == hoa)._portal_open()
        _xml_id(env, f"demo_mail_message_bell_{name}", message)


def _mark_read(env, user):
    """The person used Mark all as read before."""
    env[MODEL_MAIL_NOTIFICATION]._portal_mark_all_read(user)
