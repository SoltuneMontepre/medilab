def migrate(cr, _version):
    # The laboratory's demo bank account is named after its model, so an installed one keeps its record.
    cr.execute(
        """
        UPDATE ir_model_data
           SET name = 'demo_res_partner_bank_company'
         WHERE module = 'sol_demo'
           AND name = 'demo_company_bank_account'
        """
    )
