def migrate(cr, _version):
    # Before sample collection is no longer a balance choice; such orders keep the default, before the report.
    cr.execute("UPDATE sale_order SET balance_due = 'before_report' WHERE balance_due = 'before_collection'")
