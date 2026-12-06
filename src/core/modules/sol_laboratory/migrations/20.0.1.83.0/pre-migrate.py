def migrate(cr, _version):
    # The operations board takes the Tasks app's path from the dashboard it replaces, before the board's action loads.
    cr.execute(
        """
        UPDATE ir_act_client SET path = NULL
         WHERE id IN (SELECT res_id FROM ir_model_data
                       WHERE module = %s AND name = %s AND model = %s)
        """,
        ("sol_laboratory", "action_medilab_task_dashboard", "ir.actions.client"),
    )
