from typing import TYPE_CHECKING

from odoo import api, fields, models

from odoo.addons.sol_laboratory.constants.models import MODEL_PARAMETER_METHOD, MODEL_TASK
from odoo.addons.sol_laboratory.constants.tasks import WAY_SETUP_ACTION, WAY_SETUP_TRIGGER
from odoo.addons.sol_laboratory.services.translations import in_every_language

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_parameter_method as ParameterMethodSetupBase
else:
    ParameterMethodSetupBase = object


# Cách Thử: the tasks that ask a department to complete the setup of a way an order needs, closed once it can be done.
class ParameterMethodSetup(models.Model, ParameterMethodSetupBase):
    _inherit = MODEL_PARAMETER_METHOD

    def write(self, vals):
        result = super().write(vals)
        if vals.get("active") is False:
            # An archived way is no longer set up, so its setup task no longer applies.
            self.env[MODEL_TASK]._cancel_for_document(self, WAY_SETUP_ACTION)
        self._close_completed_setup()
        return result

    @api.model
    def _cancel_archived_setup(self):
        """Cancel the open setup tasks of the ways archived before their setup was complete."""
        tasks = self.env[MODEL_TASK]
        open_tasks = tasks.sudo().search(tasks._system_tasks_domain(self._name, WAY_SETUP_ACTION))
        ways = self.sudo().with_context(active_test=False).browse(set(open_tasks.mapped("document_id"))).exists()
        tasks._cancel_for_document(ways.filtered(lambda way: not way.active), WAY_SETUP_ACTION)

    def _ask_setup(self, reference):
        """Give each in-house way whose setup lacks something a task in its department's queue to complete it, naming
        what it lacks and the document asking, unless one is open. Returns the ways given a task."""
        tasks = self.env[MODEL_TASK].sudo()
        asked = self.browse()
        for way in self.sudo():
            if not way._setup_gaps() or tasks._system_tasks_of(way, WAY_SETUP_ACTION):
                continue
            asked |= way
            note = in_every_language(
                self.env,
                lambda lang, way=way: "\n".join(
                    [
                        way.with_context(lang=lang).env._("%s cannot be scheduled for now:", reference),
                        *(f"- {message}" for _cause, message in way.with_context(lang=lang)._setup_gaps()),
                    ]
                ),
            )
            tasks._create_for_event(WAY_SETUP_TRIGGER, way, department=way.department_id, note=note)
        return asked

    def _setup_asked(self):
        """The ways with an open task asking their department to complete their setup."""
        open_tasks = self.env[MODEL_TASK].sudo()._system_tasks_of(self, WAY_SETUP_ACTION)
        return self.filtered(lambda way: way.id in open_tasks.mapped("document_id"))

    def _close_completed_setup(self):
        """Close the open setup tasks of the ways that now lack nothing."""
        open_tasks = self.env[MODEL_TASK].sudo()._system_tasks_of(self, WAY_SETUP_ACTION)
        ways = self.sudo().browse(set(open_tasks.mapped("document_id")))
        completed = ways.filtered(lambda way: bool(way.exists() and not way._setup_gaps()))
        open_tasks.filtered(lambda task: task.document_id in completed.ids).write(
            {"status": "done", "done_at": fields.Datetime.now()}
        )
