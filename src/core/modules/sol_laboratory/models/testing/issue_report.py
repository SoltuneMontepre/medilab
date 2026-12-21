from typing import TYPE_CHECKING

from odoo import api, fields, models
from odoo.exceptions import UserError

from odoo.addons.sol_laboratory.constants.models import (
    MODEL_PERSON,
    MODEL_SAMPLE,
    MODEL_TASK,
    MODEL_TASK_TYPE,
    MODEL_TEST_REPORT,
    MODEL_TEST_REQUEST,
)
from odoo.addons.sol_laboratory.constants.tasks import SAMPLE_COLLECTION_CODE
from odoo.addons.sol_laboratory.services.translations import in_every_language

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_issue_report as IssueReportBase
else:
    IssueReportBase = object


# Báo Cáo Sự Cố: lets Lab Head, department heads, or Sales report a spoiled sample or wrong result
# and immediately trigger a new sample collection task or a retest task.
class IssueReport(models.TransientModel, IssueReportBase):
    _name = "medilab.issue.report"
    _description = "Report an Issue"

    if not TYPE_CHECKING:
        # The test request affected by the issue.
        request_id = fields.Many2one(MODEL_TEST_REQUEST, string="Test Request", required=True, readonly=True)
        # Samples covered by this issue (defaults to all samples of the request or report).
        sample_ids = fields.Many2many(
            MODEL_SAMPLE,
            string="Samples",
            domain="[('request_id', '=', request_id)]",
            required=True,
        )
        # Category of what went wrong.
        issue_type = fields.Selection(
            [
                ("sample_spoiled", "Sample spoiled / insufficient"),
                ("wrong_result", "Wrong result"),
                ("other", "Other issue"),
            ],
            string="What happened",
            required=True,
            default="sample_spoiled",
        )
        # Follow-up action created automatically on confirm.
        resolution = fields.Selection(
            [
                ("recollect", "Re-collect sample"),
                ("retest", "Redo test (same sample)"),
            ],
            string="Action",
            required=True,
            default="recollect",
        )
        # Required explanation stored on the request chatter and attached to the generated task.
        reason = fields.Text(string="Reason", required=True)

    @api.model
    def default_get(self, fields_list):
        values = super().default_get(fields_list)
        if values.get("request_id") and not values.get("sample_ids"):
            request = self.env[MODEL_TEST_REQUEST].sudo().browse(values["request_id"]).exists()
            if request and request.sample_ids:
                values["sample_ids"] = [fields.Command.set(request.sample_ids.ids)]
        report_id = self.env.context.get("default_report_id")
        if report_id and not values.get("request_id"):
            report = self.env[MODEL_TEST_REPORT].sudo().browse(report_id).exists()
            if report:
                values["request_id"] = report.request_id.id
                samples = report.sample_ids or report.request_id.sample_ids
                if samples:
                    values["sample_ids"] = [fields.Command.set(samples.ids)]
        return values

    @api.onchange("issue_type")
    def _onchange_issue_type(self):
        if self.issue_type == "wrong_result":
            self.resolution = "retest"
        elif self.issue_type == "sample_spoiled":
            self.resolution = "recollect"

    def action_confirm(self):
        self.ensure_one()
        if not self.sample_ids:
            raise UserError(self.env._("Select at least one sample."))
        if not (self.reason or "").strip():
            raise UserError(self.env._("Enter a reason for reporting this issue."))

        person = self.env[MODEL_PERSON]._current()
        now = fields.Datetime.now()
        request = self.request_id.sudo()
        samples = self.sample_ids.sudo()
        reason_text = (self.reason or "").strip()
        issue_label = dict(self._fields["issue_type"]._description_selection(self.env)).get(
            str(self.issue_type or ""), ""
        )
        resolution_label = dict(self._fields["resolution"]._description_selection(self.env)).get(
            str(self.resolution or ""), ""
        )
        sample_codes = ", ".join(str(code) for code in samples.mapped("code") if code)

        created_count = 0
        if self.resolution == "recollect":
            task_type = self.env[MODEL_TASK_TYPE].sudo().search([("code", "=", SAMPLE_COLLECTION_CODE)], limit=1)
            if not task_type:
                raise UserError(self.env._("Sample collection task type is missing."))
            samples.write(
                {
                    "status": "on_hold",
                    "recollection_requested_at": now,
                    "recollection_requested_by_id": person.id if person else False,
                }
            )
            address = request.customer_id.partner_id._display_address() if request.customer_id else ""
            task_note = f"{reason_text}\n{address}".strip() if address else reason_text
            for sample in samples:
                self.env[MODEL_TASK].sudo().create(
                    {
                        "type_id": task_type.id,
                        "name": in_every_language(
                            self.env,
                            lambda lang, sample=sample: self.with_context(lang=lang).env._(
                                "Collect %s again", sample.code
                            ),
                        ),
                        "document_model": MODEL_SAMPLE,
                        "document_id": sample.id,
                        "note": task_note,
                    }
                )
                created_count += 1
        else:
            for sample in samples:
                if sample.status in ("completed", "reported"):
                    sample.write({"status": "in_department"})
                active_tests = sample.test_ids.filtered(lambda test: test.status != "cancelled")
                for test in active_tests:
                    department = test._testing_department()
                    if not department:
                        continue
                    test.sudo()._open_testing_task(department, note=reason_text)
                    created_count += 1

        request.message_post(
            body=self.env._(
                "Issue reported (%(issue)s) — %(action)s for %(samples)s.\nReason: %(reason)s",
                issue=issue_label,
                action=resolution_label,
                samples=sample_codes,
                reason=reason_text,
            )
        )
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "type": "success",
                "title": self.env._("Issue reported"),
                "message": self.env._(
                    "%(action)s: %(count)s task(s) created for %(samples)s.",
                    action=resolution_label,
                    count=created_count,
                    samples=sample_codes,
                ),
                "next": {"type": "ir.actions.act_window_close"},
            },
        }
