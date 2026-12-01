import hashlib
import hmac
import logging
import os

import requests

_logger = logging.getLogger(__name__)

PAYOS_BASE_URL = "https://api-merchant.payos.vn"
CLIENT_ID = "PAYOS_CLIENT_ID"
API_KEY = "PAYOS_API_KEY"
CHECKSUM_KEY = "PAYOS_CHECKSUM_KEY"
SUCCESS_CODE = "00"
# PayOS answers HTTP 200 with this code when it has no payment request with that order code.
NOT_FOUND_CODE = "101"


class PayosClient:
    """Calls PayOS. The checksum key never leaves the signature, and the log line has no secrets."""

    def __init__(self, client_id, api_key, checksum_key):
        self.client_id = client_id
        self.api_key = api_key
        self.checksum_key = checksum_key

    def signature(self, data):
        # PayOS signs every field in alphabetical order, joined as key=value, with an empty value for null.
        raw = "&".join(f"{key}={_signed_value(data[key])}" for key in sorted(data) if key != "signature")
        return hmac.new(self.checksum_key.encode(), raw.encode(), hashlib.sha256).hexdigest()

    def matches(self, data, signature):
        if not isinstance(data, dict) or not signature:
            return False
        return hmac.compare_digest(self.signature(data), signature)

    def payment_request_signature(self, amount, cancel_url, description, order_code, return_url):
        # The payment request signs these five fields in this order, not the alphabetical form.
        raw = (
            f"amount={amount}&cancelUrl={cancel_url}&description={description}"
            f"&orderCode={order_code}&returnUrl={return_url}"
        )
        return hmac.new(self.checksum_key.encode(), raw.encode(), hashlib.sha256).hexdigest()

    def request(self, method, path, payload=None):
        # One network call, so tests replace this method. The line names the call, never the keys.
        order_code = (payload or {}).get("orderCode")
        if order_code is None and path.rsplit("/", 1)[-1].isdigit():
            order_code = path.rsplit("/", 1)[-1]
        _logger.info("PayOS %s %s order %s", method, path, order_code)
        response = requests.request(
            method,
            f"{PAYOS_BASE_URL}{path}",
            json=payload,
            headers={"x-client-id": self.client_id, "x-api-key": self.api_key},
            timeout=30,
        )
        # A missing order is HTTP 404 or code 101. Any other error still raises.
        if response.status_code == 404:
            return None
        response.raise_for_status()
        body = response.json()
        code = body.get("code") if isinstance(body, dict) else None
        if code == NOT_FOUND_CODE:
            return None
        if code not in (None, SUCCESS_CODE):
            raise requests.HTTPError(f"PayOS {method} {path} returned code {code}")
        return body


def _signed_value(value):
    if value is None or value in ("null", "undefined"):
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    return value


def payos_webhook_client_from_env():
    """A client that checks webhook signatures when the checksum key is set. It never calls PayOS."""
    checksum_key = os.environ.get(CHECKSUM_KEY)
    if not checksum_key:
        return None
    return PayosClient(None, None, checksum_key)


def payos_client_from_env():
    """A client when all three secrets are set; otherwise nothing, and PayOS is not called."""
    client_id = os.environ.get(CLIENT_ID)
    api_key = os.environ.get(API_KEY)
    checksum_key = os.environ.get(CHECKSUM_KEY)
    if not client_id or not api_key or not checksum_key:
        return None
    return PayosClient(client_id, api_key, checksum_key)
