def migrate(cr, _version):
    # Users without a time zone read server-rendered times in UTC; they start in their company's, as new users do.
    cr.execute(
        """
        UPDATE res_partner partner
           SET tz = company.tz
          FROM res_users users
          JOIN res_company company ON company.id = users.company_id
         WHERE partner.id = users.partner_id
           AND COALESCE(partner.tz, '') = ''
           AND company.tz IS NOT NULL
        """
    )
