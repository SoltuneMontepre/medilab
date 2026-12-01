from odoo.tools import SQL


def migrate(cr, _version):
    # Receiving a sample handed it over to its departments, before labels were tracked: a sample already handed over
    # counts as labelled when it was received.
    cr.execute(
        SQL(
            "UPDATE medilab_sample sample SET label_printed_at = COALESCE(sample.received_at, sample.write_date)"
            " WHERE sample.label_printed_at IS NULL"
            " AND EXISTS (SELECT 1 FROM medilab_sample_handover handover WHERE handover.sample_id = sample.id)"
        )
    )
    # A received sample that a department has already scanned is held by that department.
    cr.execute(
        SQL(
            "UPDATE medilab_sample sample SET status = 'in_department'"
            " WHERE sample.status = 'received' AND EXISTS ("
            " SELECT 1 FROM medilab_sample_handover handover"
            " WHERE handover.sample_id = sample.id AND handover.received_at IS NOT NULL)"
        )
    )
    # The list of handovers was renamed; dropping its Vietnamese name lets the upgrade load the new one.
    cr.execute(
        SQL(
            "UPDATE ir_act_window record SET name = record.name - 'vi_VN' FROM ir_model_data data"
            " WHERE data.model = 'ir.actions.act_window' AND data.res_id = record.id"
            " AND data.module = 'sol_laboratory' AND data.name = 'action_medilab_sample_handover'"
        )
    )
