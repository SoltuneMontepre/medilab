"""Text kept as it was written, in every language, for a translated field that never follows later changes."""

from collections.abc import Callable

from odoo.api import Environment
from odoo.sql_db import Cursor
from odoo.tools import SQL

from odoo.addons.sol_laboratory.constants.models import MODEL_RES_LANG

# The table and translated columns of each kind of record a module's terms translate.
TRANSLATED_COLUMNS = {
    "ir.model.fields": ("ir_model_fields", ("field_description", "help")),
    "ir.model.fields.selection": ("ir_model_fields_selection", ("name",)),
    "ir.ui.view": ("ir_ui_view", ("arch_db",)),
    "ir.ui.menu": ("ir_ui_menu", ("name",)),
    "ir.actions.act_window": ("ir_act_window", ("name",)),
    "ir.actions.server": ("ir_act_server", ("name",)),
    "mail.message.subtype": ("mail_message_subtype", ("name", "description")),
    "res.groups": ("res_groups", ("name", "comment")),
    "medilab.role": ("medilab_role", ("name",)),
    "medilab.accreditation.certificate": ("medilab_accreditation_certificate", ("name",)),
    "medilab.approval.level": ("medilab_approval_level", ("name",)),
    "medilab.location": ("medilab_location", ("name",)),
    "medilab.permission": ("medilab_permission", ("name",)),
    "medilab.scheduled.job": ("medilab_scheduled_job", ("name",)),
}


def in_every_language(env: Environment, text_of: Callable[[str], str]) -> dict[str, str]:
    """The text in each installed language, from a function of the language's code, to write to a translated field so
    that whoever reads it later reads their own language."""
    return {code: text_of(code) for code, _name in env[MODEL_RES_LANG].get_installed()}


def reload_vietnamese(cr: Cursor, module: str, references: list[tuple[str, str]]) -> None:
    """Drop the Vietnamese of a module's records, given as model and external id name, whose translation changed. An
    upgrade keeps the translation a record already has, so it then loads the new one from the module's terms."""
    for model, name in references:
        table, columns = TRANSLATED_COLUMNS[model]
        for column in columns:
            cr.execute(
                SQL(
                    "UPDATE %(table)s record SET %(column)s = record.%(column)s - 'vi_VN' FROM ir_model_data data"
                    " WHERE data.module = %(module)s AND data.model = %(model)s AND data.name = %(name)s"
                    " AND data.res_id = record.id",
                    table=SQL.identifier(table),
                    column=SQL.identifier(column),
                    module=module,
                    model=model,
                    name=name,
                )
            )
