import logging
from datetime import datetime, timedelta
from typing import Literal

from odoo import fields

from .demo_report_templates import prepare_report, report_templates_seeded
from .demo_results import _enter, _received_request, _test
from odoo.addons.sol_laboratory.constants.models import MODEL_TEST_REPORT

REJECTION = "Lead in sample 1 reads above last month's blank; check the digestion blank and measure again."
# Who took the reports handed over in person.
HANDED_TO = "Phạm Thị Hoa"

_logger = logging.getLogger(__name__)


def seed_reports(env):
    """Test reports of Nước Uống Sạch, whose portal user downloads the issued ones: a draft whose prepared PDF waits
    for the lab head beside a cancelled test and a result the head of department entered and approved, a rejected one
    with a result sent back, issued ones in Vietnamese, English and both, numbered in last month and this one, which Sales
    sent to the customer by e-mail and twice in person, and one whose PDF the digital signing demo signs, or fails to sign, at
    issue. Without the demo templates the reports wait for their PDF."""
    if env.ref("sol_demo.demo_test_report_draft", raise_if_not_found=False):
        return
    lead = env.ref("sol_demo.demo_test_parameter_lead")
    cadmium = env.ref("sol_demo.demo_test_parameter_cadmium")
    lab_head = env.ref("sol_demo.demo_res_users_lab_head")
    requests = {
        "draft": _completed_request(
            env,
            (
                ("Nước máy sau bể chứa, điểm lấy BC-41", (lead, cadmium)),
                ("Nước sau hệ thống lọc RO, điểm lấy RO-42", (lead, cadmium)),
            ),
            cancelled=((1, cadmium),),
            by_head=((1, lead),),
        ),
        "rejected": _completed_request(env, (("Nước máy vòi bếp, điểm lấy NB-43", (lead, cadmium)),)),
        "by_post": _completed_request(
            env,
            (("Nước máy khu văn phòng, điểm lấy VP-44", (lead, cadmium)),),
            report_language="vi",
            delivery_method="post",
            delivery_note="Gửi bưu điện đến 12 Nguyễn Huệ, Quận 1, TP. Hồ Chí Minh",
        ),
        "by_email": _completed_request(
            env,
            (("Tap water after the storage tank, sampling point BC-45", (lead, cadmium)),),
            report_language="en",
            delivery_method="email",
            report_recipient_id=env.ref("sol_demo.demo_res_partner_hoa").id,
        ),
        "in_person": _completed_request(env, (("Nước sau bể lọc tổng, điểm lấy BL-46", (lead, cadmium)),)),
        "pending": _completed_request(env, (("Nước máy hộ gia đình, điểm lấy HGĐ-47", (lead, cadmium)),)),
        "handed_over": _completed_request(env, (("Nước máy sau đồng hồ tổng, điểm lấy ĐH-48", (lead, cadmium)),)),
    }
    reports = {
        name: env[MODEL_TEST_REPORT].search([("request_id", "=", request.id)]) for name, request in requests.items()
    }
    reports["rejected"].with_user(lab_head).action_reject(
        REJECTION, _test(requests["rejected"].sample_ids, lead).result_ids
    )
    if report_templates_seeded(env):
        # The e-mailed report's PDF was first prepared last month, so the issued reports carry numbers of two months.
        reports["by_email"]._reserve_number(fields.Date.today().replace(day=1) - timedelta(days=1))
        for name in ("draft", "by_post", "by_email", "in_person", "handed_over", "pending"):
            prepare_report(env, reports[name])
        for name in ("by_email", "in_person", "handed_over"):
            reports[name].with_user(lab_head).action_sign()
        # Sales e-mails one report and agrees two in-person pickups, which sample delivery staff record.
        start_delivery(env, reports["by_email"], "email", env.ref("sol_demo.demo_res_partner_hoa"))
        customer = env.ref("sol_demo.demo_customer_nuoc_sach").partner_id
        staff = env.ref("sol_demo.demo_res_users_sample_delivery_staff")
        for name in ("in_person", "handed_over"):
            start_delivery(env, reports[name], "in_person", customer)
            reports[name].with_user(staff).action_record_delivery(HANDED_TO)
    else:
        _logger.warning("The demo report templates are missing: the demo reports wait for their PDF, unissued.")

    records = {f"demo_test_report_{name}": report for name, report in reports.items()}
    if reports["draft"].candidate_ids:
        records["demo_test_report_candidate_draft"] = reports["draft"].candidate_ids
    env["ir.model.data"]._update_xmlids(
        [{"xml_id": f"sol_demo.{xml_id}", "record": record, "noupdate": True} for xml_id, record in records.items()]
    )


def start_delivery(
    env,
    report,
    method: str,
    recipient,
    note: str | Literal[False] = False,
    pickup_at: datetime | Literal[False] = False,
):
    """Sales starts the delivery, as on the order. A report seeded before its order exists is started with full
    rights."""
    sales = env.ref("sol_demo.demo_res_users_sales")
    report.with_user(sales).sudo()._start_delivery(method, recipient, note=note, pickup_at=pickup_at)


def _completed_request(env, samples, cancelled=(), by_head=(), **values):
    """A received request of Nước Uống Sạch whose results are all approved, except the tests cancelled."""
    request = _received_request(
        env,
        env.ref("sol_demo.demo_customer_nuoc_sach"),
        samples,
        committed_date=fields.Date.today() + timedelta(days=5),
        **values,
    )
    _approve_all(env, request, cancelled, by_head)
    return request


def _approve_all(env, request, cancelled=(), by_head=()):
    """Enter, sign and approve a passing result of every test of the request, and cancel the tests given as
    (sample index, parameter); the head of department enters, sends and approves the tests given in by_head."""
    tester = env.ref("sol_demo.demo_res_users_tester")
    head = env.ref("sol_demo.demo_res_users_head_of_chemistry")
    for index, sample in enumerate(request.sample_ids.sorted("id")):
        for test in sample.test_ids:
            if (index, test.parameter_id) in cancelled:
                test.with_user(head).action_cancel("Too little sample was left for cadmium after the lead digestion.")
                continue
            value = 0.004 if test.parameter_id == env.ref("sol_demo.demo_test_parameter_lead") else 0.001
            entrant = head if (index, test.parameter_id) in by_head else tester
            result = _enter(env, entrant, test, value=value, conclusion="pass")
            result.with_user(entrant).action_sign()
            result.with_user(head).action_sign()
