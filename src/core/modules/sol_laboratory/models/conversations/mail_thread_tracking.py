from typing import TYPE_CHECKING

from odoo import models

from odoo.addons.sol_laboratory.constants.models import MODEL_IR_QWEB, MODEL_MAIL_THREAD, MODEL_RES_LANG
from odoo.addons.sol_laboratory.services.translations import in_every_language

if TYPE_CHECKING:
    from medilab_model_types import Model_mail_thread as MailThreadBase
else:
    MailThreadBase = object

# The values of a tracked change in each installed language, kept on the change until its message is created.
READER_TRACKING = "medilab_reader_tracking"
# Set while a change is written in another language, so that writing it does not write every language again.
WRITING_LANGUAGE = "medilab_tracking_language"
TRACKING_TEMPLATE = "mail.mail_tracking_template"
# The values of a change the chatter shows.
SHOWN_VALUES = ("old_value", "new_value", "field_label", "company_name")
# What Odoo writes, untranslated, for an empty value.
ODOO_EMPTY = "None"


def _in_env(value, env):
    """A value of a change, its records read in the environment."""
    return value.with_env(env) if isinstance(value, models.BaseModel) else value


# Luồng Trao Đổi: the changes a chatter shows are kept in every installed language, so each reader reads them in their
# own language whoever made them.
class MailThreadTracking(models.AbstractModel, MailThreadBase):
    _inherit = MODEL_MAIL_THREAD

    def _create_mail_tracking_values(self, initial_value, new_value, col_name, col_info):
        values = super()._create_mail_tracking_values(initial_value, new_value, col_name, col_info)
        field = self._fields.get(col_name)
        # A property of a properties field is labelled by its definition, which is not translated.
        if self.env.context.get(WRITING_LANGUAGE) or (field and field.type == "properties"):
            return values
        values[READER_TRACKING] = {
            code: self._tracking_in_language(code, initial_value, new_value, col_name, col_info)
            for code, _name in self.env[MODEL_RES_LANG].get_installed()
        }
        return values

    def _tracking_in_language(self, code, initial_value, new_value, col_name, col_info):
        """The values of a change the chatter shows, as Odoo writes them in the language."""
        record = self.with_context(lang=code, **{WRITING_LANGUAGE: True})
        if col_name in record._fields:
            col_info = {**col_info, **record.fields_get([col_name], attributes=("selection", "string"))[col_name]}
        values = record._create_mail_tracking_values(
            _in_env(initial_value, record.env), _in_env(new_value, record.env), col_name, col_info
        )
        empty = record.env._("None")
        for key, value in (("old_value", initial_value), ("new_value", new_value)):
            if not value and values.get(key) == ODOO_EMPTY:
                values[key] = empty
        return {key: values[key] for key in SHOWN_VALUES if key in values}

    def _get_message_create_valid_field_names(self):
        return super()._get_message_create_valid_field_names() | {"reader_body"}

    def _message_create(self, values_list):
        for values in values_list:
            changes = values.get("tracking_values") or []
            languages = [change.pop(READER_TRACKING, None) for change in changes]
            if changes and all(languages) and not values.get("reader_body"):
                values["reader_body"] = self._tracking_reader_body(values.get("body"), changes, languages)
        return super()._message_create(values_list)

    def _tracking_reader_body(self, body, changes, languages):
        """The body of a message with changes in every installed language: the changes Odoo wrote in the language of
        whoever made them are written again in each language. False when the body does not hold them as written."""
        written = self._tracking_html(changes)
        if not body or not written or written not in body:
            return False
        return in_every_language(
            self.env,
            lambda code: body.replace(
                written,
                self._tracking_html(
                    [{**change, **language.get(code, {})} for change, language in zip(changes, languages, strict=True)]
                ),
                1,
            ),
        )

    def _tracking_html(self, changes):
        """The changes as Odoo writes them in a message's body."""
        return self.env[MODEL_IR_QWEB]._render(TRACKING_TEMPLATE, {"trackingValues": list(reversed(changes))}).strip()
