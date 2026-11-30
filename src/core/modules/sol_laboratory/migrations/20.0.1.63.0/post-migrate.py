from odoo.tools import SQL

# The list of templates and its menu were renamed; dropping their Vietnamese names lets the upgrade load the new ones.
RENAMED = (
    ("ir_act_window", "ir.actions.act_window", "action_medilab_report_template"),
    ("ir_ui_menu", "ir.ui.menu", "menu_report_template"),
)


def migrate(cr, _version):
    for table, model, name in RENAMED:
        cr.execute(
            SQL(
                "UPDATE %s record SET name = record.name - 'vi_VN' FROM ir_model_data data"
                " WHERE data.model = %s AND data.res_id = record.id AND data.module = 'sol_laboratory' AND data.name = %s",
                SQL.identifier(table),
                model,
                name,
            )
        )
