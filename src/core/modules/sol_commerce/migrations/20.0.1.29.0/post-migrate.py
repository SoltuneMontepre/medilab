from odoo import api, models
from odoo.api import SUPERUSER_ID

from odoo.addons.sol_commerce.constants.models import MODEL_ACCOUNT_PAYMENT, MODEL_SALE_ORDER
from odoo.addons.sol_commerce.constants.orders import NOTIFIED_STATUSES
from odoo.addons.sol_laboratory.constants.models import MODEL_MAIL_MESSAGE, MODEL_RES_LANG
from odoo.addons.sol_laboratory.services.translations import in_every_language


def migrate(cr, _version):
    # Texts the system wrote in one language before it kept them in every language are written again in each one.
    env = api.Environment(cr, SUPERUSER_ID, {})
    _keep_notices(env)
    _keep_prefilled_addresses(env)


def _keep_notices(env):
    # The notices of orders and payments, whose text names no value that changed since.
    messages = env[MODEL_MAIL_MESSAGE]
    orders = env[MODEL_SALE_ORDER].with_context(active_test=False)
    payments = env[MODEL_ACCOUNT_PAYMENT]
    for message in messages.search([("notification_key", "=like", "order:%")]):
        _kind, record, status = message.notification_key.split(":")
        order = orders.browse(int(record)).exists()
        if order and status in NOTIFIED_STATUSES:
            subject, body = order._status_notice(status)
            message._keep_in_every_language(body, subject)
    for message in messages.search([("notification_key", "=like", "payment:%")]):
        _kind, record, kind = message.notification_key.split(":")
        payment = payments.browse(int(record)).exists()
        if payment:
            message._keep_in_every_language(payment._notice_text(kind))


def _keep_prefilled_addresses(env):
    # A pickup address still as the customer's address was written in one language, so not edited since.
    langs = [code for code, _name in env[MODEL_RES_LANG].get_installed()]
    orders = env[MODEL_SALE_ORDER].with_context(active_test=False).search([("collection_address", "!=", False)])
    for order in orders:
        customer = order.customer_id

        def address(lang, customer=customer):
            return customer.with_context(lang=lang)._display_address(without_name=True)

        if customer and order.collection_address.replace("\r\n", "\n") in {address(lang) for lang in langs}:
            # The same address in every language changes no collection, so an order whose collection started takes it
            # too: write past the order's guard on its collection details.
            models.BaseModel.write(order, {"collection_address": in_every_language(env, address)})
