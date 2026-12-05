from datetime import timedelta

from odoo import fields
from odoo.fields import Command, Domain

from .demo_dispatches import BOTTLES, HEAD_OF_DEPARTMENT, NORTHERN_WAY, SURFACE_WATER, _accept, _received_tests
from .demo_orders import _xml_id, seed_request_orders
from odoo.addons.sol_laboratory.constants.models import MODEL_MAIL_NOTIFICATION, MODEL_SUBCONTRACT_DISPATCH
from odoo.addons.sol_laboratory.constants.notifications import EVENT_DISPATCH_SENT
from odoo.addons.sol_laboratory.services.record_id import persisted_id

OVERDUE_SAMPLE = ("Nước giếng khoan ấp Bình Thạnh",)
CANCELLED_SAMPLE = ("Nước kênh Ba Bò xã Bình Chuẩn",)


def seed_dispatch_notices(env):
    """demo.subcontractor's notices: the dispatch the sample delivery staff carry to Công ty TNHH Kiểm nghiệm Phương
    Bắc is sent with its notice; a lead dispatch sent ten days ago, whose results were expected three days ago and
    whose samples Phương Bắc has not confirmed, is overdue with the notice the daily job sends; and a sent lead dispatch
    whose test request the customer cancelled tells Phương Bắc its test is cancelled. Of the sent notices only the newest
    dispatch's is unread, beside the overdue, cancelled test and rejected result notices. The two dispatches' requests
    get their orders, as every demo request does."""
    env.ref("sol_demo.demo_subcontract_dispatch_courier")._notify_sent()
    today = fields.Date.today()
    overdue = env.ref("sol_demo.demo_subcontract_dispatch_overdue", raise_if_not_found=False)
    if not overdue:
        overdue = _sent_alone(env, OVERDUE_SAMPLE, today - timedelta(days=10), today - timedelta(days=3))
        _xml_id(env, "demo_subcontract_dispatch_overdue", overdue)
    overdue._notify_overdue()
    cancelled = env.ref("sol_demo.demo_subcontract_dispatch_test_cancelled", raise_if_not_found=False)
    if not cancelled:
        cancelled = _sent_alone(env, CANCELLED_SAMPLE, today, today + timedelta(days=6))
        cancelled.sample_test_ids.sample_id.request_id.sudo().action_cancel()
        _xml_id(env, "demo_subcontract_dispatch_test_cancelled", cancelled)
    _read_older_sent_notices(env, cancelled)
    seed_request_orders(env)


def _read_older_sent_notices(env, newest):
    """demo.subcontractor has read the notices of the dispatches sent to Phương Bắc before the newest one."""
    person = env.ref("sol_demo.demo_res_users_subcontractor")
    notices = env[MODEL_MAIL_NOTIFICATION].sudo()
    notices.search(
        notices._portal_unread_domain(person)
        & Domain("mail_message_id.subtype_id.code", "=", EVENT_DISPATCH_SENT)
        & Domain("mail_message_id.res_id", "!=", newest.id)
    ).write({"portal_read_at": fields.Datetime.now()})


def _sent_alone(env, names, sent_date, expected_date):
    """A lead test of a received surface water sample, outsourced to Phương Bắc and sent in a dispatch of its own with
    the sample delivery staff, so Phương Bắc's draft dispatch keeps its tests."""
    head = env.ref(HEAD_OF_DEPARTMENT)
    way = env.ref(NORTHERN_WAY)
    test = _received_tests(env, "nuoc_sach", SURFACE_WATER, "lead", names, BOTTLES)
    draft = _accept(head, test, way)
    dispatch = draft
    if draft.sample_test_ids != test:
        draft.sample_test_ids = [Command.unlink(persisted_id(test))]
        dispatch = (
            env[MODEL_SUBCONTRACT_DISPATCH]
            .with_user(head)
            .create(
                {"subcontractor_id": way.subcontractor_id.id, "sample_test_ids": [Command.link(persisted_id(test))]}
            )
        )
    dispatch.write(
        {
            "sent_date": sent_date,
            "expected_date": expected_date,
            "courier_id": env.ref("sol_demo.demo_person_sample_delivery_staff").id,
        }
    )
    dispatch.action_send()
    return dispatch
