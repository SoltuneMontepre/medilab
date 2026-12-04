from typing import TYPE_CHECKING

from odoo import api, models

from odoo.addons.sol_laboratory.constants.models import (
    MODEL_MAIL_MESSAGE,
    MODEL_MAIL_MESSAGE_SUBTYPE,
    MODEL_NOTIFICATION_PREFERENCE,
    MODEL_SUBCONTRACT_DISPATCH,
)
from odoo.addons.sol_laboratory.constants.notifications import CHANNEL_EMAIL, CHANNEL_POPUP, SUBCONTRACTOR_EVENTS

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_notification_preference as NotificationPreferenceBase
else:
    NotificationPreferenceBase = object


# Tuỳ Chọn Thông Báo: the choices a subcontractor's person makes in the portal.
class NotificationPreferencePortal(models.Model, NotificationPreferenceBase):
    _inherit = MODEL_NOTIFICATION_PREFERENCE

    @api.model
    def _portal_subcontractor_rows(self):
        """The events that reach the signed-in subcontractor's person, in the order the page lists them, with whether
        each reaches them by email and in the portal; empty for anyone who does not work for a subcontractor. A
        mandatory event is always on."""
        user = self.env.user
        if not self.env[MODEL_SUBCONTRACT_DISPATCH]._portal_subcontractors(user):
            return []
        events = self.env[MODEL_MAIL_MESSAGE_SUBTYPE].sudo().search([("code", "in", SUBCONTRACTOR_EVENTS)])
        messages = self.env[MODEL_MAIL_MESSAGE].sudo()
        rows = []
        for event in events.sorted(lambda event: SUBCONTRACTOR_EVENTS.index(event.code)):
            popup, email, _push = messages._preferred_channels(user, event)
            rows.append(
                {
                    "event": event,
                    "mandatory": event.mandatory,
                    "email": email or event.mandatory,
                    "popup": popup or event.mandatory,
                }
            )
        return rows

    @api.model
    def _portal_save_subcontractor_choices(self, chosen):
        """Keep on the channels of the subcontractor's events named in ``chosen`` as ``<event code>:<channel>`` and
        turn the others off; a mandatory event stays on."""
        for row in self._portal_subcontractor_rows():
            event = row["event"]
            if event.mandatory:
                continue
            for channel in (CHANNEL_EMAIL, CHANNEL_POPUP):
                self.set_own(event, channel, f"{event.code}:{channel}" in chosen)
