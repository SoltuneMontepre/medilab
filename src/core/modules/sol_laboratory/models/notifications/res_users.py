from typing import TYPE_CHECKING

from odoo import api, models

from odoo.addons.sol_laboratory.constants.models import MODEL_MAIL_NOTIFICATION, MODEL_RES_USERS

if TYPE_CHECKING:
    from medilab_model_types import Model_res_users as ResUsersNotificationBase
else:
    ResUsersNotificationBase = object


# Người Dùng: the laboratory's people receive their notifications in the application unless they choose e-mail.
class ResUsersNotificationType(models.Model, ResUsersNotificationBase):
    _inherit = MODEL_RES_USERS

    @api.model_create_multi
    def create(self, vals_list):
        """Put each new internal user on Odoo's "In Odoo" notifications, unless its creation chose a channel. A person's
        user is created with only the internal user group, so Odoo's default groups cannot give it. Portal users stay on
        e-mail, the only channel Odoo allows them."""
        users = super().create(vals_list)
        unchosen = [user.id for user, vals in zip(users, vals_list, strict=True) if "notification_type" not in vals]
        users.browse(unchosen).filtered(lambda user: not user.share and user.notification_type != "inbox").write(
            {"notification_type": "inbox"}
        )
        return users

    @api.model
    def _move_staff_to_inbox(self):
        """Put every internal user on "In Odoo" notifications: at install those created before the module, such as the
        administrator, and on the upgrade that brought this default everyone. The notices already e-mailed to them are
        marked read first, as Odoo marks its own e-mails, so their counter shows only what is left to read in the
        application. Customers' notices stay unread."""
        staff = self.sudo().with_context(active_test=False).search([("share", "=", False)])
        self.env[MODEL_MAIL_NOTIFICATION].sudo().search(
            [
                ("res_partner_id", "in", staff.partner_id.ids),
                ("notification_type", "=", "email"),
                ("is_read", "=", False),
            ]
        ).write({"is_read": True})
        staff.filtered(lambda user: user.notification_type == "email").write({"notification_type": "inbox"})
