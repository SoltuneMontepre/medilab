def migrate(cr, _version):
    # The laboratory's upgrade dropped the result file formats and their columns. Odoo never deletes the external ids
    # of demo records that load without updates, so those of the demo AAS format and its lead column go here.
    cr.execute(
        """
        DELETE FROM ir_model_data
         WHERE module = 'sol_demo' AND model IN ('medilab.result.file.format', 'medilab.result.file.column')
        """
    )
