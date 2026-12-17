"""Digital signing: its jobs, the statuses of the laboratory's certificate, the context that prints without it and the
address of the verification page."""

DIGITAL_SIGNING_JOB = "digital_signing.sign"
SIGNING_CERTIFICATES_JOB = "digital_signing.certificates"

CERTIFICATE_VALID = "valid"
CERTIFICATE_EXPIRED = "expired"
CERTIFICATE_REVOKED = "revoked"

# Context key that renders a report as it is, without returning or making its digitally signed PDF.
UNSIGNED_PRINT_CONTEXT = "medilab_unsigned_print"

# The public page where anyone checks a signed PDF; every signed PDF prints it. A test report's own page is under it,
# at the report's verification token.
VERIFY_PATH = "/verify"
# The environment variable with the public address of the system, such as https://lims.example.com, that printed reports
# give for their verification page. Without it they give web.base.url.
PUBLIC_URL_VARIABLE = "MEDILAB_PUBLIC_URL"
# The random bytes of a report's verification token: 128 bits.
VERIFICATION_TOKEN_BYTES = 16
# The width and height of the picture of a report's verification QR code, in pixels.
VERIFICATION_QR_PIXELS = 300
