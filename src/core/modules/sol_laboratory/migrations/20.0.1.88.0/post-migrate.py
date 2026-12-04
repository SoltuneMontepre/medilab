from odoo.addons.sol_laboratory.services.translations import reload_vietnamese

# Records whose Vietnamese changed: a reported test request or sample has its report issued, not yet sent to the
# customer.
CHANGED = [
    ("ir.model.fields.selection", "selection__medilab_test_request__status__reported"),
    ("ir.model.fields.selection", "selection__medilab_sample__status__reported"),
]


# A report whose delivery was recorded stayed issued, and its test request reported. Both are sent to the customer
# now; a replaced report stays replaced, and its request waits for the replacement to be sent.
def migrate(cr, _version):
    cr.execute(
        "UPDATE medilab_test_report SET status = 'delivered' WHERE status = 'issued' AND delivered_at IS NOT NULL"
    )
    cr.execute(
        """
        UPDATE medilab_test_request request SET status = 'delivered'
         WHERE request.status = 'reported'
           AND EXISTS (
               SELECT 1 FROM medilab_test_report report
                WHERE report.request_id = request.id AND report.status = 'delivered'
           )
        """
    )
    reload_vietnamese(cr, "sol_laboratory", CHANGED)
