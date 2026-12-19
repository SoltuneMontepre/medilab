from typing import TYPE_CHECKING

from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.tools import format_list

from odoo.addons.sol_laboratory.constants.models import MODEL_SAMPLE, MODEL_SAMPLE_HANDOVER
from odoo.addons.sol_laboratory.constants.xml_ids import SAMPLE_LABEL_REPORT
from odoo.addons.sol_laboratory.models.sample_collection.sample_handover import HANDOVER_STATUSES

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_sample as SampleLabelHandoverBase
else:
    SampleLabelHandoverBase = object

HANDOVER_STEPS = [
    ("wait", "Not Received"),
    ("sign", "Customer Signature"),
    ("print", "Print Label"),
    ("attach", "Attach Label"),
    ("hand_over", "Ready to Hand Over"),
    ("done", "Handed Over"),
]


# Mẫu: the steps staff take to hand a received sample to its departments: print its label, attach it, hand it over.
class SampleLabelHandover(models.Model, SampleLabelHandoverBase):
    _inherit = MODEL_SAMPLE

    if not TYPE_CHECKING:
        # When staff confirmed the printed label is attached to the sample.
        label_attached_at = fields.Datetime(string="Label Attached At", readonly=True, copy=False)
        # The departments the sample goes to, each with where its handover stands.
        handover_departments = fields.Char(string="Hand Over To", compute="_compute_handover_step")
        # True while a department has been handed the sample and has not received it, so the handover can be taken back.
        can_take_back_handover = fields.Boolean(compute="_compute_handover_step")
        # The next step the sample needs before it is with its departments.
        handover_step = fields.Selection(HANDOVER_STEPS, string="Handover Step", compute="_compute_handover_step")

    @api.depends(
        "status", "label_ready", "label_printed_at", "label_attached_at", "handover_ids.received_at", "test_ids"
    )
    def _compute_handover_step(self):
        for sample in self:
            departments = sample._departments_to_hand_over()
            handovers = sample.sudo().handover_ids
            states = [self.env._("%s (to do)", department.name) for department in departments]
            states += [
                self.env._("%(department)s (received)", department=handover.department_id.name)
                if handover.received_at
                else self.env._("%(department)s (delivering)", department=handover.department_id.name)
                for handover in handovers
            ]
            sample.handover_departments = format_list(self.env, states)
            sample.can_take_back_handover = any(not handover.received_at for handover in handovers)
            if sample.status not in HANDOVER_STATUSES:
                sample.handover_step = "wait"
            elif not departments:
                sample.handover_step = "done"
            elif not sample.sudo().label_printed_at:
                sample.handover_step = "print" if sample.label_ready else "sign"
            elif not sample.sudo().label_attached_at:
                sample.handover_step = "attach"
            else:
                sample.handover_step = "hand_over"

    def _in_step(self, step):
        """The samples waiting for the given step."""
        return self.filtered(lambda sample: sample.handover_step == step)

    def action_print_label_step(self):
        """Print the labels of the samples that have none yet, or reprint those they have."""
        labels = self._samples_for_labels()
        labels._mark_labels_printed()
        labels.request_id._start_department_handover()
        return self.env.ref(SAMPLE_LABEL_REPORT).report_action(labels)

    def action_attach_label(self):
        """Record that staff attached the printed labels to the samples."""
        unprinted = self.filtered(lambda sample: not sample.sudo().label_printed_at)
        if unprinted:
            raise UserError(
                self.env._("Print the label of %s before attaching it.", format_list(self.env, unprinted.mapped("code")))
            )
        self.sudo().filtered(lambda sample: not sample.label_attached_at).write(
            {"label_attached_at": fields.Datetime.now()}
        )
        self.request_id._start_department_handover()

    def action_hand_over_step(self):
        """Hand each sample over to every department it still goes to, once its label is attached."""
        loose = self.filtered(lambda sample: not sample.sudo().label_attached_at)
        if loose:
            raise UserError(
                self.env._("Attach the label of %s before handing it over.", format_list(self.env, loose.mapped("code")))
            )
        self.request_id._start_department_handover()
        handovers = self.env[MODEL_SAMPLE_HANDOVER]
        for sample in self:
            for department in sample._departments_to_hand_over():
                handovers |= handovers.hand_over(sample.ids, department.id)
        return handovers

    def action_take_back_handover(self):
        """Take back the handovers no department has received yet, to hand the samples over again. A handover the
        department received stays."""
        for sample in self:
            delivering = sample.sudo().handover_ids.filtered(lambda handover: not handover.received_at)
            if not delivering:
                raise UserError(
                    self.env._("Every department already received %s; nothing is left to take back.", sample.code)
                )
            delivering.unlink()
        self.request_id._queue_department_handover(self._current_person())
