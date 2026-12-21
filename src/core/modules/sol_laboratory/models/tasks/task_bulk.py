from odoo import models
from odoo.exceptions import UserError

from odoo.addons.sol_laboratory.constants.models import MODEL_TASK

# Reasons listed in the notice of an action on a selection; the rest are counted.
REASONS_SHOWN = 3


# Nhiệm Vụ: the list's actions on the selected tasks. Each task is acted on alone, so one task the action does not suit
# is skipped with its reason instead of refusing the others.
class TaskBulk(models.Model):
    _inherit = MODEL_TASK

    def action_claim_selected(self):
        return self._act_on_each("action_claim", self.env._("%s claimed"), self.env._("Nothing claimed"))

    def action_start_selected(self):
        return self._act_on_each("action_start", self.env._("%s started"), self.env._("Nothing started"))

    def action_done_selected(self):
        return self._act_on_each("action_done", self.env._("%s marked done"), self.env._("Nothing marked done"))

    def action_confirm_receipt_selected(self):
        return self._act_on_each(
            "action_confirm_handover_receipt",
            self.env._("%s received"),
            self.env._("Nothing received"),
        )

    def action_cancel_selected(self):
        return self._act_on_each("action_cancel", self.env._("%s cancelled"), self.env._("Nothing cancelled"))

    def _act_on_each(self, method, done_message, none_message):
        """Run the action on each task in its own savepoint and tell how many it suited and why it skipped the
        others; the list reloads either way, so no task shows a state it left."""
        done = 0
        reasons = []
        for task in self:
            try:
                with self.env.cr.savepoint():
                    getattr(task, method)()
                done += 1
            except UserError as error:
                reasons.append(str(error.args[0]))
        title = done_message % self._count_tasks(done) if done else none_message
        lines = []
        if reasons:
            lines.append(self.env._("Skipped %s:", self._count_tasks(len(reasons))))
            lines.extend(f"• {reason}" for reason in reasons[:REASONS_SHOWN])
            if len(reasons) > REASONS_SHOWN:
                lines.append(self.env._("and %s more.", len(reasons) - REASONS_SHOWN))
        if not reasons:
            notice_type = "success"
        elif done:
            notice_type = "warning"
        else:
            notice_type = "danger"
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": title,
                "message": "\n".join(lines),
                "className": "o_ml_tw_bulk_notice",
                "type": notice_type,
                "sticky": bool(reasons),
                "next": {"type": "ir.actions.client", "tag": "soft_reload"},
            },
        }

    def _count_tasks(self, count):
        return self.env._("1 task") if count == 1 else self.env._("%s tasks", count)
