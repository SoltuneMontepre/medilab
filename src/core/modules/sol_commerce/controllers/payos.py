import json
from urllib.parse import urlencode

from odoo import http
from odoo.http import request

from odoo.addons.sol_commerce.constants.models import MODEL_PAYMENT_TRANSACTION
from odoo.addons.sol_commerce.services.payos_client import payos_webhook_client_from_env
from odoo.addons.sol_laboratory.constants.models import MODEL_AUDIT_ENTRY
from odoo.addons.sol_laboratory.constants.routes import FRONTEND_PAGE
from odoo.addons.sol_laboratory.services.request_env import request_env

# Seconds before the return page reads a payment that is being confirmed again.
RETURN_REFRESH_SECONDS = 10


class PayosController(http.Controller):
    @http.route("/payment/payos/webhook", type="http", auth="public", methods=["POST"], csrf=False)
    def payos_webhook(self):
        entries = request_env()[MODEL_AUDIT_ENTRY]
        try:
            body = json.loads(request.httprequest.get_data(as_text=True) or "{}")
        except json.JSONDecodeError:
            entries._log_event("error", request_env()._("PayOS webhook refused: the body is not JSON"))
            return request.make_response("invalid", status=400)
        client = payos_webhook_client_from_env()
        data = body.get("data")
        if client is None or not client.matches(data, body.get("signature")):
            entries._log_event("error", request_env()._("PayOS webhook refused: the signature does not match"))
            return request.make_response("invalid signature", status=400)
        transactions = request_env()[MODEL_PAYMENT_TRANSACTION].sudo()._payos_apply_webhook(data)
        entries._log_event(
            "integration",
            request_env()._("PayOS reported a transfer for the payment link %s", data.get("orderCode")),
            transactions or None,
        )
        return request.make_response("ok", status=200)

    @http.route("/payment/payos/return", type="http", auth="public", csrf=False, **FRONTEND_PAGE)
    def payos_return(self, **kwargs):
        # The query string comes from the browser. Only transfers the webhook or the poll recorded count as paid.
        order_code = str(kwargs.get("orderCode") or "")
        transactions = request_env()[MODEL_PAYMENT_TRANSACTION].sudo()
        link = transactions._payos_link(order_code) if order_code.isdigit() else transactions
        check_url = f"/payment/payos/return?{urlencode({'orderCode': order_code})}"
        document_kind, document_url = self._payos_return_document(link)
        return request.render(
            "sol_commerce.portal_payos_return",
            {
                "status": link._payos_return_status(cancelled=kwargs.get("cancel") == "true"),
                "check_url": check_url,
                "refresh": f"{RETURN_REFRESH_SECONDS};url={check_url}",
                "document_kind": document_kind,
                "document_url": document_url,
            },
        )

    def _payos_return_document(self, link):
        """The portal page of what the link pays, when the visitor may open it."""
        user = request_env().user
        payment_request = link.payment_request_id
        if payment_request:
            order = payment_request.order_id
            if not order._owned_by(user):
                return False, False
            suffix = "/quotation" if payment_request.kind == "advance" else ""
            return "order", f"/orders/{order.id}{suffix}"
        invoice = link.invoice_ids[:1]
        if invoice and invoice.with_user(user).has_access("read"):
            return "invoice", f"/my/invoices/{invoice.id}"
        return False, False
