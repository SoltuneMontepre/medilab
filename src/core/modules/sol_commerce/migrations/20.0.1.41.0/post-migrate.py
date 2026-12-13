def migrate(cr, _version):
    # A claimed order back in draft after its quotation was sent is being revised; its quotation no longer reads as the
    # customer's last answer.
    cr.execute(
        """
        UPDATE sale_order SET quotation_follow_up = 'revising'
         WHERE order_status = 'claimed' AND state = 'draft'
           AND EXISTS (SELECT 1 FROM medilab_quotation quotation WHERE quotation.order_id = sale_order.id)
        """
    )
