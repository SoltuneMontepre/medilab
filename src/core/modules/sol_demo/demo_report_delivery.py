import logging
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from odoo import fields

from .demo_report_templates import prepare_report, report_templates_seeded
from .demo_reports import _completed_request, start_delivery
from odoo.addons.sol_laboratory.constants.models import MODEL_TASK, MODEL_TEST_REPORT
from odoo.addons.sol_laboratory.constants.tasks import POST_ACTION

_logger = logging.getLogger(__name__)

# The issued reports whose delivery the demo walks, with their sample and how far their delivery went.
DELIVERIES = (
    ("pickup_appointment", "Nước khoáng Thạch Bích 1 L, lô 1009"),
    ("pickup", "Nước tinh khiết Aquafina 500 mL, lô 1010"),
    ("posting", "Nước khoáng Vĩnh Hảo 500 mL, lô 1011"),
    ("posting_claimed", "Nước tinh khiết Lavie 350 mL, lô 1012"),
    ("posted", "Nước khoáng Đảnh Thạnh 500 mL, lô 1013"),
    ("late", "Nước tinh khiết Satori 500 mL, lô 1014"),
)
POSTAL_ADDRESS = "Phòng Hành chính, 12 Nguyễn Huệ, Quận 1, TP. Hồ Chí Minh"
# Days ago the late report was issued, past the 3 days after which a waiting report is flagged.
LATE_DAYS = 6
# Days from today to the pickup appointment, beyond the reminder the day before, and its local hour.
APPOINTMENT_DAYS = 2
APPOINTMENT_HOUR = 10


def seed_report_deliveries(env):
    """Issued reports of Nước Uống Sạch in every step of their delivery, which Sales starts: an in-person pickup with an
    appointment and one without, a posting task open and one claimed by sample delivery staff, one posted and
    recorded, and one waiting for Sales past the days after which it is flagged late; the reports e-mailed and handed
    over in person are seeded with the other reports. Without the demo templates the reports wait for their PDF."""
    if env.ref("sol_demo.demo_test_report_pickup_appointment", raise_if_not_found=False):
        return
    reports = {}
    for name, sample in DELIVERIES:
        lead = env.ref("sol_demo.demo_test_parameter_lead")
        cadmium = env.ref("sol_demo.demo_test_parameter_cadmium")
        request = _completed_request(env, ((sample, (lead, cadmium)),))
        reports[name] = env[MODEL_TEST_REPORT].search([("request_id", "=", request.id)])
    env["ir.model.data"]._update_xmlids(
        [
            {"xml_id": f"sol_demo.demo_test_report_{name}", "record": report, "noupdate": True}
            for name, report in reports.items()
        ]
    )
    if not report_templates_seeded(env):
        _logger.warning("The demo report templates are missing: the demo reports wait for their PDF, unissued.")
        return
    lab_head = env.ref("sol_demo.demo_res_users_lab_head")
    for report in reports.values():
        prepare_report(env, report)
        report.with_user(lab_head).action_sign()
    reports["late"].sudo().issued_at = fields.Datetime.now() - timedelta(days=LATE_DAYS)
    customer = env.ref("sol_demo.demo_customer_nuoc_sach").partner_id
    start_delivery(env, reports["pickup_appointment"], "in_person", customer, pickup_at=_appointment(env))
    start_delivery(env, reports["pickup"], "in_person", customer)
    for name in ("posting", "posting_claimed", "posted"):
        start_delivery(env, reports[name], "post", customer, note=POSTAL_ADDRESS)
    staff = env.ref("sol_demo.demo_res_users_sample_delivery_staff")
    for name in ("posting_claimed", "posted"):
        env[MODEL_TASK]._system_tasks_of(reports[name], POST_ACTION).with_user(staff).action_claim()
    reports["posted"].with_user(staff).action_record_delivery(customer.name)


def _appointment(env):
    zone = ZoneInfo(env.company.tz or "UTC")
    day = fields.Date.context_today(env.user.with_context(tz=env.company.tz)) + timedelta(days=APPOINTMENT_DAYS)
    local = datetime.combine(day, time(APPOINTMENT_HOUR), tzinfo=zone)
    return local.astimezone(ZoneInfo("UTC")).replace(tzinfo=None)
