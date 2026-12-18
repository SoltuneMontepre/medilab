"""Signing a hash with the laboratory's certificate through VNPT SmartCA's remote signing.

With the subscriber's password and TOTP key, SmartCA signs at once (SmartCA TH); without them, the certificate holder
confirms each signing in the VNPT SmartCA app while the client waits. The secrets come from the environment and are
never logged.
"""

import base64
import logging
import os
import re
import time
import unicodedata
import uuid

import requests

from odoo.addons.auth_totp.models.totp import DIGITS, TIMESTEP, hotp

_logger = logging.getLogger(__name__)

DEFAULT_URL = "https://gwsca.vnpt.vn/sca/sp769"
URL = "VNPT_SMARTCA_URL"
CLIENT_ID = "VNPT_SMARTCA_CLIENT_ID"
CLIENT_SECRET = "VNPT_SMARTCA_CLIENT_SECRET"
USER_ID = "VNPT_SMARTCA_USER_ID"
PASSWORD = "VNPT_SMARTCA_PASSWORD"
TOTP_SECRET = "VNPT_SMARTCA_TOTP_SECRET"
TIMEOUT = 60
# Seconds the client waits for the certificate holder to confirm a signing in the app, and between two checks. The
# wait and the report's rendering stay within the 100 seconds Cloudflare keeps a request open.
CONFIRMATION_WAIT = 60
CONFIRMATION_INTERVAL = 3
# The status_code of an answer SmartCA accepted.
SUCCESS = 200
# The message of a signing SmartCA no longer waits for.
EXPIRED = "EXPIRED"
# The message of a signing the certificate holder refused in the app.
REJECTED = "REJECTED"
# SmartCA shows a document id of unaccented letters, digits, underscores, hyphens and spaces only.
NAME_UNSAFE = re.compile(r"[^A-Za-z0-9_\- ]")
NAME_LENGTH = 60


class VnptSmartcaError(Exception):
    """VNPT SmartCA is not configured, cannot be reached or did not sign; a later attempt can still succeed."""


class VnptSmartcaRejected(VnptSmartcaError):
    """The certificate holder refused the signing in the VNPT SmartCA app; only a person asks for it again."""


class VnptSmartcaClient:
    """One VNPT SmartCA subscriber, reached through the laboratory's integration account."""

    def __init__(self, url, client_id, client_secret, user_id, password=None, totp_secret=None):
        self.url = url.rstrip("/")
        self.client_id = client_id
        self.client_secret = client_secret
        self.user_id = user_id
        self.password = password
        self.totp_secret = totp_secret

    @property
    def automatic(self):
        """True when SmartCA signs without a confirmation in the app."""
        return bool(self.password and self.totp_secret)

    def certificates(self):
        """The subscriber's certificates as SmartCA reports them, each with its serial number, chain and status."""
        body = self._post(
            "/v1/credentials/get_certificate",
            {**self._account(), "serial_number": "", "transaction_id": _transaction()},
        )
        certificates = (body.get("data") or {}).get("user_certificates")
        if not isinstance(certificates, list):
            raise VnptSmartcaError("VNPT SmartCA returned no list of certificates")
        return certificates

    def sign_hash(self, serial_number, digest, document_name, description=None):
        """The RSA signature the certificate makes of a SHA-256 digest. The app shows the description, the document
        name by default."""
        transaction = _transaction()
        request = {
            **self._account(),
            "transaction_id": transaction,
            "transaction_desc": description or document_name,
            "serial_number": serial_number,
            "sign_files": [
                {
                    "data_to_be_signed": digest.hex(),
                    "doc_id": _document_name(document_name),
                    "file_type": "pdf",
                    "sign_type": "hash",
                }
            ],
        }
        if self.automatic:
            body = self._post("/v2/signatures/sign", {**request, "password": self.password, "otp": self._otp()})
            sad = (body.get("data") or {}).get("sad")
            if not sad:
                raise VnptSmartcaError("VNPT SmartCA returned no signing activation data")
            body = self._post(
                "/v2/signatures/confirm",
                {**self._account(), "password": self.password, "sad": sad, "transaction_id": transaction},
            )
            signature = _signature(body)
            if not signature:
                raise VnptSmartcaError("VNPT SmartCA returned no signature")
            return signature
        body = self._post("/v1/signatures/sign", request)
        if not (body.get("data") or {}).get("tran_code"):
            raise VnptSmartcaError("VNPT SmartCA returned no transaction code")
        return self._confirmed_signature(transaction)

    def _confirmed_signature(self, transaction):
        # SmartCA finds a signing by the transaction id the client sent, and reports one that waits for the app's
        # confirmation without a signature, so any answer without one is checked again until the holder refuses it, it
        # expires or the wait ends.
        deadline = time.monotonic() + CONFIRMATION_WAIT
        while True:
            body = self._post(f"/v1/signatures/sign/{transaction}/status", {}, accept_refusal=True)
            signature = _signature(body)
            if signature:
                return signature
            if body.get("message") == REJECTED:
                raise VnptSmartcaRejected("The certificate holder refused the signing in the VNPT SmartCA app")
            if body.get("message") == EXPIRED:
                raise VnptSmartcaError("The signing expired before the certificate holder confirmed it in the app")
            if time.monotonic() >= deadline:
                raise VnptSmartcaError(
                    f"The certificate holder did not confirm the signing in the VNPT SmartCA app "
                    f"({body.get('status_code')}: {_details(body)})"
                )
            time.sleep(CONFIRMATION_INTERVAL)

    def _otp(self):
        try:
            key = base64.b32decode(_base32(self.totp_secret))
        except ValueError as error:
            raise VnptSmartcaError(f"{TOTP_SECRET} is not a base32 key") from error
        return str(hotp(key, int(time.time() // TIMESTEP))).zfill(DIGITS)

    def _account(self):
        return {"sp_id": self.client_id, "sp_password": self.client_secret, "user_id": self.user_id}

    def _post(self, path, payload, accept_refusal=False):
        # The one network call, so tests replace this method. The line names the call, never the secrets.
        _logger.info("VNPT SmartCA POST %s", path)
        try:
            response = requests.post(f"{self.url}{path}", json=payload, timeout=TIMEOUT)
        except requests.RequestException as error:
            raise VnptSmartcaError(f"VNPT SmartCA could not be reached: {type(error).__name__}") from error
        try:
            body = response.json()
        except ValueError:
            body = None
        if not isinstance(body, dict):
            raise VnptSmartcaError(f"VNPT SmartCA {path} answered HTTP {response.status_code}")
        if response.status_code >= 400:
            raise VnptSmartcaError(f"VNPT SmartCA {path} answered HTTP {response.status_code}: {_details(body)}")
        if body.get("status_code") != SUCCESS and not accept_refusal:
            raise VnptSmartcaError(f"VNPT SmartCA {path} answered {body.get('status_code')}: {_details(body)}")
        return body


def vnpt_smartca_client():
    """The client of the subscriber set in the environment; refuses when a variable is missing."""
    values = [os.environ.get(name) for name in (CLIENT_ID, CLIENT_SECRET, USER_ID)]
    if not all(values):
        raise VnptSmartcaError(f"VNPT SmartCA is not configured: set {CLIENT_ID}, {CLIENT_SECRET} and {USER_ID}")
    return VnptSmartcaClient(
        os.environ.get(URL) or DEFAULT_URL,
        *values,
        password=os.environ.get(PASSWORD),
        totp_secret=os.environ.get(TOTP_SECRET),
    )


def _transaction():
    return str(uuid.uuid4())


def _signature(body):
    signatures = (body.get("data") or {}).get("signatures") or []
    value = signatures[0].get("signature_value") if signatures and isinstance(signatures[0], dict) else None
    return base64.b64decode(value) if value else None


def _details(body):
    # SmartCA explains a refusal in its message, and a malformed request in a list of errors per field.
    errors = body.get("errors")
    if isinstance(errors, dict) and errors:
        return "; ".join(f"{field}: {', '.join(map(str, problems))}" for field, problems in errors.items())
    return body.get("message") or body.get("title") or "no details"


def _base32(secret):
    key = re.sub(r"\s", "", secret).upper().rstrip("=")
    return key + "=" * (-len(key) % 8)


def _document_name(name):
    ascii_name = unicodedata.normalize("NFKD", name or "").encode("ascii", "ignore").decode()
    return NAME_UNSAFE.sub("", ascii_name).strip()[:NAME_LENGTH] or "document"
