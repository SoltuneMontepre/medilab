import base64
import io
import os
import secrets
from datetime import UTC, datetime, timedelta
from unittest.mock import patch

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa, utils
from cryptography.x509.oid import NameOID

from .report_case import ReportCase
from odoo.addons.sol_laboratory.constants.models import MODEL_DIGITAL_SIGNATURE, MODEL_SIGNING_CERTIFICATE
from odoo.addons.sol_laboratory.constants.settings import DIGITAL_SIGNING_PARAMETER
from odoo.addons.sol_laboratory.constants.signing import CERTIFICATE_REVOKED
from odoo.addons.sol_laboratory.services.report_stamp import marker
from odoo.addons.sol_laboratory.services.vnpt_smartca_client import (
    CLIENT_ID,
    CLIENT_SECRET,
    USER_ID,
    VnptSmartcaClient,
    VnptSmartcaError,
)
from odoo.addons.sol_laboratory.tests.report_pdfs import report_pdf

CREDENTIAL = secrets.token_hex(16)
ACCOUNT = {CLIENT_ID: "4330-medilab.apps.smartcaapi.com", CLIENT_SECRET: "client-secret", USER_ID: "0312345678"}
SIGN_PATHS = ("/v1/signatures/sign", "/v2/signatures/sign")
# Seconds SmartCA waits for the holder's confirmation in the app.
EXPIRES_IN = 300
ACTIVE = "Đang hoạt động"


def self_signed(name, days):
    """A private key and the DER of a certificate of it that stays valid for the days given."""
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    subject = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, name)])
    now = datetime.now(UTC)
    certificate = (
        x509.CertificateBuilder()
        .subject_name(subject)
        .issuer_name(subject)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(days=1))
        .not_valid_after(now + timedelta(days=days))
        .sign(key, hashes.SHA256())
    )
    return key, certificate.public_bytes(serialization.Encoding.DER)


def patch_report_pdf(case, pdf=None, renders=None):
    """Stub ir.actions.report._pre_render_qweb_pdf so tests return a PDF without spawning wkhtmltopdf. Without a PDF
    given, each record renders as a page with the signature box marker of its id, as the built-in test report does."""

    def pre_render(printing, report_ref, res_ids=None, data=None):
        res_id = res_ids if isinstance(res_ids, int) else (res_ids or [False])[0]
        if renders is not None:
            renders.append(res_id)
        pdf_bytes = pdf if pdf is not None else report_pdf(marker(res_id))
        return {res_id: {"stream": io.BytesIO(pdf_bytes), "attachment": None}}, "pdf"

    case.patch(type(case.env["ir.actions.report"]), "_pre_render_qweb_pdf", pre_render)


class FakeSmartca:
    """VNPT SmartCA as its API answers: it reports the laboratory's certificate and signs hashes with its key, once the
    certificate holder confirmed in the app, which they do at once unless they wait, refuse or let it expire. A SmartCA
    TH subscription signs with the activation data of its signing. While down, every call fails as an unreachable
    service does."""

    def __init__(self, key, der):
        self.key = key
        self.der = der
        # The key that signs hashes; another key than the certificate's makes signatures it does not verify.
        self.signing_key = key
        self.down = False
        # True while the certificate holder refuses every signing in the app.
        self.refusing = False
        # True while the certificate holder has not confirmed the signings in the app yet.
        self.waiting = False
        # True once SmartCA no longer waits for the signings in the app.
        self.expired = False
        self.certificate_status: str | None = ACTIVE
        self.calls = []
        # Signatures waiting to be read, by the transaction id the client sent.
        self.confirmed = {}

    def post(self, client, path, payload, accept_refusal=False):
        if self.down:
            raise VnptSmartcaError("VNPT SmartCA could not be reached: ConnectionError")
        self.calls.append((path, payload))
        if path.endswith("/get_certificate"):
            return {
                "status_code": 200,
                "message": "Success",
                "data": {
                    "user_certificates": [
                        {
                            "service_type": "SMARTCA",
                            "cert_id": "047db43a-4038-471f-9843-cc52e0b5a194",
                            "cert_status": self.certificate_status,
                            "serial_number": CREDENTIAL,
                            "cert_data": base64.b64encode(self.der).decode(),
                            "chain_data": {"ca_cert": None, "root_cert": None},
                            "transaction_id": payload["transaction_id"],
                        }
                    ]
                },
            }
        if path.endswith("/status"):
            transaction = path.split("/")[-2]
            if transaction not in self.confirmed:
                return {"status_code": 404, "message": "sig_tran_not_exist", "data": None}
            if self.refusing:
                self.confirmed.pop(transaction)
                return {"status_code": 200, "message": "REJECTED", "data": {"signatures": None}}
            if self.expired:
                return {"status_code": 200, "message": "EXPIRED", "data": {"expired_in": 0, "signatures": None}}
            if self.waiting:
                return {"status_code": 200, "message": "PENDING", "data": {"signatures": None}}
            return {
                "status_code": 200,
                "message": "SUCCESS",
                "data": {"transaction_id": transaction, "signatures": [self.confirmed[transaction]]},
            }
        if path.endswith("/confirm"):
            return {"status_code": 200, "message": "SUCCESS", "data": {"signatures": [self.confirmed[payload["sad"]]]}}
        sign_file = payload["sign_files"][0]
        digest = bytes.fromhex(sign_file["data_to_be_signed"])
        signature = self.signing_key.sign(digest, padding.PKCS1v15(), utils.Prehashed(hashes.SHA256()))
        self.confirmed[payload["transaction_id"]] = {
            "doc_id": sign_file["doc_id"],
            "signature_value": base64.b64encode(signature).decode(),
            "timestamp_signature": None,
        }
        return {
            "status_code": 200,
            "message": "sig_wait_for_user_confirm",
            "data": {
                "transaction_id": payload["transaction_id"],
                "tran_code": f"tran-{len(self.calls)}",
                "expired_in": EXPIRES_IN,
                **({"sad": payload["transaction_id"]} if path == "/v2/signatures/sign" else {}),
            },
        }

    def signings(self):
        return [call for call in self.calls if call[0] in SIGN_PATHS]

    def checks(self):
        return [call for call in self.calls if call[0].endswith("/status")]


class SigningCase(ReportCase):
    """Digital signing is on, with a VNPT SmartCA subscriber whose laboratory certificate is valid for a year. Reports
    render, and ONLYOFFICE converts prepared reports, as a page with the report's signature box, since tests have no
    PDF engine."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.key, cls.der = self_signed("Phong Thu Nghiem An Phu", 365)
        # A PDF of no report, which carries no digital signature.
        cls.pdf = report_pdf()

    def setUp(self):
        super().setUp()
        self.smartca = smartca = FakeSmartca(self.key, self.der)
        self.patch(
            VnptSmartcaClient,
            "_post",
            lambda client, path, payload, accept_refusal=False: smartca.post(client, path, payload, accept_refusal),
        )
        self.startPatcher(patch.dict(os.environ, ACCOUNT))
        # The reports rendered, by their ids.
        self.renders = renders = []
        patch_report_pdf(self, renders=renders)
        self.env["ir.config_parameter"].set_bool(DIGITAL_SIGNING_PARAMETER, True)
        certificates = self.env[MODEL_SIGNING_CERTIFICATE]
        certificates._refresh()
        # Certificates the database already holds, such as the demo data's, do not sign in these tests.
        certificates.search([("credential_id", "!=", CREDENTIAL)]).write({"status": CERTIFICATE_REVOKED})

    def digital_signature(self, report):
        return self.env[MODEL_DIGITAL_SIGNATURE].search(
            [("document_model", "=", report._name), ("document_id", "=", report.id)]
        )

    def issue(self):
        """The report of the lead request, signed by the lab head."""
        self.complete()
        report = self.report()
        self.sign(report)
        return report
