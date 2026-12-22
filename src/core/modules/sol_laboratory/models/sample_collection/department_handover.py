from typing import TYPE_CHECKING, Any

from markupsafe import Markup

from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.fields import Command
from odoo.tools import format_list

from odoo.addons.sol_laboratory.constants.models import (
    MODEL_DEPARTMENT,
    MODEL_DEPARTMENT_HANDOVER,
    MODEL_SAMPLE,
    MODEL_SAMPLE_HANDOVER,
)
from odoo.addons.sol_laboratory.constants.xml_ids import DEPARTMENT_HANDOVER_ACTION, SAMPLE_LABEL_REPORT

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_department_handover as DepartmentHandoverBase
else:
    DepartmentHandoverBase = object

CLOSE_DIALOG = {"type": "ir.actions.act_window_close"}


# Bàn Giao Tới Phòng Ban: the samples sample delivery staff select on the web and the departments they hand them to.
class DepartmentHandover(models.TransientModel, DepartmentHandoverBase):
    _name = MODEL_DEPARTMENT_HANDOVER
    _description = "Hand Over to a Department"

    if not TYPE_CHECKING:
        # The received samples handed over.
        sample_ids = fields.Many2many(MODEL_SAMPLE, string="Samples", required=True)
        # The departments that test a selected sample and do not have it yet, which are the ones offered.
        available_department_ids = fields.Many2many(
            MODEL_DEPARTMENT, string="Available Departments", compute="_compute_available_department_ids"
        )
        # The departments the samples are handed over to; each gets the selected samples it tests.
        department_ids = fields.Many2many(
            MODEL_DEPARTMENT,
            string="Departments",
            domain="[('id', 'in', available_department_ids)]",
            compute="_compute_department_ids",
            store=True,
            readonly=False,
            precompute=True,
        )
        # The samples and the departments chosen for each sample.
        line_ids = fields.One2many(
            "medilab.department.handover.line",
            "wizard_id",
            string="Samples",
            compute="_compute_line_ids",
            store=True,
            readonly=False,
            precompute=True,
        )
        # The labels of the samples, shown for review before they are printed.
        label_preview = fields.Html(compute="_compute_label_preview", sanitize=False)
        # Whether a selected sample still has no printed label, so its label must be printed first.
        labels_pending = fields.Boolean(compute="_compute_labels_pending")
        # Whether the labels were printed from this dialog.
        printed = fields.Boolean(readonly=True)
        # Staff confirm the printed labels are attached to the samples before handing them over.
        label_attached = fields.Boolean(string="The labels are printed and attached to the samples")
        # The handovers confirming the dialog made, which it shows until their departments receive the samples.
        handover_ids = fields.Many2many(MODEL_SAMPLE_HANDOVER, string="Handovers", readonly=True)

    @api.depends("sample_ids")
    def _compute_available_department_ids(self):
        for wizard in self:
            wizard.available_department_ids = wizard._remaining_departments()

    def _remaining_departments(self):
        """The departments that test a selected sample and have no handover of it yet."""
        self.ensure_one()
        departments = self.env[MODEL_DEPARTMENT]
        for sample in self.sample_ids:
            departments |= sample._departments_to_hand_over()
        return departments

    @api.depends("sample_ids")
    def _compute_department_ids(self):
        for wizard in self:
            wizard.department_ids = wizard._remaining_departments()

    @api.depends("sample_ids")
    def _compute_line_ids(self):
        for wizard in self:
            lines = [Command.clear()]
            for sample in wizard.sample_ids:
                origin = sample._origin or sample
                departments = origin._departments_to_hand_over()
                lines.append(
                    Command.create(
                        {
                            "sample_id": origin.id,
                            "department_ids": [Command.set(departments.ids)],
                        }
                    )
                )
            wizard.line_ids = lines

    def _handover_plan(self):
        """The samples each chosen department receives: those selected per row, or across all rows by department."""
        self.ensure_one()
        if self.line_ids:
            plan: dict[Any, Any] = {}
            for line in self.line_ids:
                sample = line.sample_id._origin or line.sample_id
                allowed = sample._departments_to_hand_over()
                for department in line.department_ids:
                    dept = department._origin or department
                    if dept not in allowed:
                        continue
                    plan[dept] = plan.get(dept, self.env[MODEL_SAMPLE]) | sample
            return plan
        return {
            department: self.sample_ids.filtered(
                lambda sample, dept=department: (dept._origin or dept) in sample._departments_to_hand_over()
            )
            for department in self.department_ids
        }

    @api.depends("sample_ids.label_printed_at")
    def _compute_labels_pending(self):
        for wizard in self:
            wizard.labels_pending = any(not sample.sudo().label_printed_at for sample in wizard.sample_ids)

    @api.depends("sample_ids", "department_ids")
    def _compute_label_preview(self):
        chip = Markup("<span class='o_ml_dept_chip'>%s</span>")
        row = Markup("<tr><td class='o_ml_preview_code'>%s</td><td>%s</td><td>%s</td></tr>")
        header = Markup("<thead><tr><th>%s</th><th>%s</th><th>%s</th></tr></thead>")
        for wizard in self:
            plan = wizard._handover_plan()
            rows = Markup("").join(
                row
                % (
                    sample.code,
                    sample.sample_type_id.display_name or "",
                    Markup(" ").join(chip % d.display_name for d, samples in plan.items() if sample in samples)
                    or Markup("<span class='text-muted'>—</span>"),
                )
                for sample in wizard.sample_ids
            )
            head = header % (
                wizard.env._("Sample"),
                wizard.env._("Sample Type"),
                wizard.env._("Departments"),
            )
            wizard.label_preview = Markup(
                "<table class='table table-sm o_ml_handover_preview_table mb-0'>%s<tbody>%s</tbody></table>"
            ) % (head, rows)

    @api.model
    def _open_for(self, samples):
        """The handover of the samples selected on the web, refused when a sample has no department left or its label cannot be printed yet."""
        finished = samples.filtered(lambda sample: not sample._departments_to_hand_over())
        if finished:
            raise UserError(
                self.env._("No department is left to hand %s over to.", format_list(self.env, finished.mapped("code")))
            )
        unlabelled = samples.filtered(lambda sample: not sample.sudo().label_printed_at)
        if unlabelled:
            unlabelled._samples_for_labels()
        action = self.env["ir.actions.act_window"]._for_xml_id(DEPARTMENT_HANDOVER_ACTION)
        action["context"] = {"active_model": MODEL_SAMPLE, "active_ids": samples.ids}
        return action

    @api.model
    def default_get(self, fields_list):
        values = super().default_get(fields_list)
        if self.env.context.get("active_model") == MODEL_SAMPLE and "sample_ids" in fields_list:
            values["sample_ids"] = [fields.Command.set(self.env.context.get("active_ids") or [])]
        return values

    def action_print_label(self):
        """Mark the labels printed, which splits a sample into its portions, and return the labels to print. The dialog
        stays open for staff to confirm the labels are attached."""
        self.ensure_one()
        labels = self.sample_ids._samples_for_labels()
        labels._mark_labels_printed()
        self.printed = True
        return self.env.ref(SAMPLE_LABEL_REPORT).report_action(labels, config=False)

    def action_confirm(self):
        """Hand each department its samples, once the labels are printed and staff confirm they are attached. The
        dialog then stays open on the handovers that are delivering, until their departments receive the samples."""
        self.ensure_one()
        if self.labels_pending:
            raise UserError(self.env._("Print the labels before handing the samples over."))
        if self.printed and not self.label_attached:
            raise UserError(self.env._("Confirm the labels are attached to the samples."))
        plan = self._handover_plan()
        if not plan:
            raise UserError(self.env._("Choose the departments to hand the samples over to."))
        if self.printed:
            self.sample_ids.action_attach_label()
        handovers = self.env[MODEL_SAMPLE_HANDOVER]
        for department, samples in plan.items():
            handovers |= self.env[MODEL_SAMPLE_HANDOVER].hand_over(samples.ids, department.id)
        message = self.env._(
            "Handed over %(samples)s to %(departments)s.",
            samples=format_list(self.env, self.sample_ids.mapped("code")),
            departments=format_list(self.env, [dept.display_name for dept in plan]),
        )
        # The dialog shows only the handovers the person may read, and waits only while one of them is delivering.
        shown = handovers._filtered_access("read")
        if any(handover.status == "delivering" for handover in shown):
            self.handover_ids = shown
            next_action = self._waiting_action()
        else:
            next_action = self._next_action()
        return self._notice(self.env._("Handover confirmed"), message, next_action)

    def action_close(self):
        """Close the dialog while it waits, leaving every handover as it is."""
        wizard = self.exists()
        if not wizard:
            return dict(CLOSE_DIALOG)
        wizard.ensure_one()
        return wizard._next_action()

    def receipt_progress(self):
        """The status of each handover the dialog shows, which it reads again every few seconds while it waits, and the
        action that ends it once no handover is delivering any more, or once the dialog itself is gone."""
        wizard = self.exists()
        if not wizard:
            return {"statuses": [], "next": dict(CLOSE_DIALOG)}
        wizard.ensure_one()
        handovers = wizard.handover_ids
        statuses = [[handover.id, handover.status] for handover in handovers]
        if any(handover.status == "delivering" for handover in handovers):
            next_action = None
        elif handovers:
            message = wizard.env._(
                "%(departments)s received %(samples)s.",
                departments=format_list(wizard.env, handovers.department_id.mapped("display_name")),
                samples=format_list(wizard.env, handovers.sample_id.mapped("code")),
            )
            next_action = wizard._notice(wizard.env._("All samples were received"), message, wizard._next_action())
        else:
            next_action = wizard._next_action()
        return {"statuses": statuses, "next": next_action}

    def _waiting_action(self):
        """The dialog again, at its step that waits for the departments to receive the samples."""
        action = self.env["ir.actions.act_window"]._for_xml_id(DEPARTMENT_HANDOVER_ACTION)
        action["res_id"] = self.id
        return action

    def _next_action(self):
        """Where the dialog leads once it closes: My Tasks when the samples' test requests have no sample left to hand
        over, else the screen it was opened from, reloaded."""
        requests = self.sample_ids.mapped("request_id")
        if requests and not requests._samples_to_hand_over():
            return self.env["ir.actions.act_window"]._for_xml_id("sol_laboratory.action_medilab_task_mine")
        return {"type": "ir.actions.client", "tag": "soft_reload"}

    def _notice(self, title, message, next_action):
        """A success notification, then the next action."""
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {"title": title, "message": message, "type": "success", "sticky": False, "next": next_action},
        }


# Dòng Bàn Giao Tới Phòng Ban: one sample in the handover dialog with the departments chosen for it.
class DepartmentHandoverLine(models.TransientModel):
    _name = "medilab.department.handover.line"
    _description = "Department Handover Line"

    # The handover dialog owning this line.
    wizard_id = fields.Many2one(MODEL_DEPARTMENT_HANDOVER, required=True, ondelete="cascade")
    # The received sample being handed over.
    sample_id = fields.Many2one(MODEL_SAMPLE, string="Sample", required=True, ondelete="cascade")
    # The customer's name for the sample.
    customer_sample_name = fields.Char(related="sample_id.customer_sample_name", readonly=True)
    # The sample type.
    sample_type_id = fields.Many2one(related="sample_id.sample_type_id", readonly=True)
    # The physical state of the sample.
    physical_state = fields.Selection(related="sample_id.physical_state", readonly=True)
    # The departments that still test this sample and have not received it yet.
    available_department_ids = fields.Many2many(
        MODEL_DEPARTMENT,
        "medilab_dept_handover_line_avail_dept_rel",
        string="Available Departments",
        compute="_compute_available_department_ids",
    )
    # The departments chosen to receive this sample.
    department_ids = fields.Many2many(
        MODEL_DEPARTMENT,
        "medilab_dept_handover_line_dept_rel",
        string="Departments",
        domain="[('id', 'in', available_department_ids)]",
    )

    @api.depends("sample_id")
    def _compute_available_department_ids(self):
        for line in self:
            sample: Any = line.sample_id._origin or line.sample_id
            line.available_department_ids = sample._departments_to_hand_over() if sample else self.env[MODEL_DEPARTMENT]
