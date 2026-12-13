def migrate(cr, _version):
    # The head of Chemistry signs in and is named after their department, as the head of Microbiology is.
    cr.execute(
        """
        UPDATE ir_model_data
           SET name = replace(name, 'head_of_department', 'head_of_chemistry')
         WHERE module = 'sol_demo'
           AND (name IN ('demo_person_head_of_department',
                         'demo_res_partner_head_of_department',
                         'demo_res_users_head_of_department',
                         'demo_laboratory_device_head_of_department_phone')
                OR name LIKE 'demo\\_parameter\\_authorization\\_head\\_of\\_department\\_%')
        """
    )
    cr.execute("UPDATE res_users SET login = 'demo.head_of_chemistry' WHERE login = 'demo.head_of_department'")
