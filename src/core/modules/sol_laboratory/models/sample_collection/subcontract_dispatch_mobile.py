from typing import TYPE_CHECKING

from odoo import models

from odoo.addons.sol_laboratory.constants.models import MODEL_SUBCONTRACT_DISPATCH
from odoo.addons.sol_laboratory.models.sample_collection.subcontract_dispatch import SENT_STATUSES
from odoo.addons.sol_laboratory.services.laboratory_api import api_date, api_datetime

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_subcontract_dispatch as SubcontractDispatchMobileBase
else:
    SubcontractDispatchMobileBase = object


# Phiếu Gửi Thầu Phụ: what Medilab Mobile reads of a dispatch and what its sample delivery staff do with it, with the
# person's rights: handing it over and recording that its delivery failed.
class SubcontractDispatchMobile(models.Model, SubcontractDispatchMobileBase):
    _name = MODEL_SUBCONTRACT_DISPATCH
    _inherit = MODEL_SUBCONTRACT_DISPATCH

    def _mobile_detail(self):
        """The dispatch as the web's form and the printed dispatch show it, with the carrier's buttons the person has.
        The subcontractor and the carrier are read with full rights, as the printed dispatch names them."""
        self.ensure_one()
        dispatch = self.sudo()
        statuses = dict(self._fields["status"]._description_selection(self.env))
        subcontractor = dispatch.subcontractor_id
        contact = subcontractor.contact_person_id
        return {
            "id": self.id,
            "code": dispatch.code or "",
            "status": dispatch.status,
            "status_label": statuses.get(dispatch.status or "", ""),
            "subcontractor": {
                "name": subcontractor.name or "",
                "address": subcontractor.partner_id._display_address().strip(),
                "contact": contact.name or "",
                "phone": contact.phone or subcontractor.partner_id.phone or "",
            },
            "courier": dispatch.courier_id.name or "",
            "carried_by_me": self.carried_by_me,
            "delivery_service": dispatch.delivery_service or "",
            "tracking_number": dispatch.tracking_number or "",
            "sent_date": api_date(dispatch.sent_date) if dispatch.status != "draft" else None,
            "expected_date": api_date(dispatch.expected_date),
            "received_date": api_date(dispatch.received_date),
            "failure_reason": dispatch.failure_reason or "",
            "note": dispatch.note or "",
            "hand_over_refusal": (
                self._send_refusal(carrier=False) if dispatch.status == "draft" and self.carried_by_me else ""
            ),
            "samples": self._mobile_samples(),
            "actions": {"hand_over": self.can_hand_over, "report_failure": self.can_report_failure},
        }

    def _mobile_samples(self):
        """The samples of the dispatch's sample tests the person may read, by lab code, each with those tests."""
        self.ensure_one()
        tests = self.sudo().sample_test_ids.sudo(False)._filtered_access("read").sudo()
        statuses = dict(tests._fields["status"]._description_selection(self.env))
        samples = tests.sample_id.sorted(lambda sample: (sample.code or "", sample.id))
        return [
            {
                "id": sample.id,
                "code": sample.code or "",
                "sample_type": sample.sample_type_id.name or "",
                "tests": [
                    {
                        "id": test.id,
                        "parameter": test.parameter_id.display_name or "",
                        "method": test.parameter_method_id.method_id.code or "",
                        "due_date": api_datetime(test.due_date),
                        "status": test.status,
                        "status_label": statuses.get(test.status or "", ""),
                    }
                    for test in tests.filtered(lambda test, sample=sample: test.sample_id == sample).sorted("id")
                ],
            }
            for sample in samples
        ]

    def _hand_over_from_phone(self, body):
        """The dispatch's sample delivery staff take it, or hand it to a delivery service with its tracking number. A
        dispatch the person already handed over is left as it is, so a call sent again after a lost answer is not
        refused."""
        self.ensure_one()
        if self.status in SENT_STATUSES and self.carried_by_me:
            return
        body = body or {}
        self._hand_over((body.get("delivery_service") or "").strip(), (body.get("tracking_number") or "").strip())

    def _report_failed_delivery_from_phone(self, reason):
        """Record that the delivery failed, with the reason. A dispatch already cancelled with a reason is left as it is
        for those who may record the failure, so a call sent again after a lost answer is not refused."""
        self.ensure_one()
        if (
            self.status == "cancelled"
            and self.sudo().failure_reason
            and (self.carried_by_me or self._has_permission("edit"))
        ):
            return
        self._report_failed_delivery(reason)
