from odoo import api
from odoo.api import SUPERUSER_ID

from odoo.addons.sol_commerce.constants.models import MODEL_PAYMENT_TRANSACTION
from odoo.addons.sol_commerce.models.invoicing.scheduled_job import PAYOS_LINK_EXISTS


def migrate(cr, _version):
    # A database that replaced another on the same PayOS channel started at the same order codes as the old one.
    env = api.Environment(cr, SUPERUSER_ID, {})
    env[MODEL_PAYMENT_TRANSACTION]._payos_start_order_codes()
    # A draft whose link failed for good was reused by every later click. It ends in error, as a link that fails now
    # does. Written in SQL, past the rules of the documents it pays.
    cr.execute(
        """
        UPDATE payment_transaction
           SET state = 'error',
               state_message = 'PayOS could not create the payment link ' || payment_transaction.reference,
               payos_link_closed = TRUE,
               last_state_change = NOW() AT TIME ZONE 'UTC'
          FROM payment_provider
         WHERE payment_provider.id = payment_transaction.provider_id
           AND payment_provider.code = 'payos'
           AND payment_transaction.state = 'draft'
           AND COALESCE(payment_transaction.payos_checkout_url, '') = ''
           AND EXISTS (
               SELECT 1
                 FROM medilab_job_item item
                 JOIN medilab_scheduled_job job ON job.id = item.job_id
                WHERE job.key = 'payos.calls'
                  AND item.status = 'failed'
                  AND item.document_model = %s
                  AND item.document_id = payment_transaction.id
                  AND item.last_error IS DISTINCT FROM %s
           )
        """,
        (MODEL_PAYMENT_TRANSACTION, PAYOS_LINK_EXISTS),
    )
