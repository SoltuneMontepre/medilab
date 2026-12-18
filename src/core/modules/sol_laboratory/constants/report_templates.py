"""States of report template versions, the data bindings of report DOCX files, the statuses of prepared PDF candidates
and the context key naming the one a signer reviewed."""

# The states of a template version: edited, used by new drafts, or kept only for the reports that used it.
DRAFT = "draft"
AVAILABLE = "available"
ARCHIVED = "archived"
# The type of document a template prints. Other modules add the types of their own documents.
DOCUMENT_TEST_REPORT = "test_report"
DOCUMENT_HANDOVER_RECORD = "handover_record"
DOCUMENT_SUBCONTRACT_DISPATCH = "subcontract_dispatch"
# The bindings of a subcontract dispatch holding one line of text, by the key of their label.
DISPATCH_SCALAR_BINDINGS = {
    "dispatch_number": "number",
    "subcontractor": "subcontractor",
    "contact_person": "contact",
    "sent_date": "sent",
    "expected_date": "expected",
    "carrier": "carrier",
}
# The binding of a subcontract dispatch holding a table, by the key of its label.
DISPATCH_BLOCK_BINDINGS = {"tests": "tests"}
# The bindings an available subcontract dispatch template must hold; a laboratory leaves out any of the others.
DISPATCH_REQUIRED_BINDINGS = ("dispatch_number", "subcontractor", "tests")
# The share of the page width each column of a dispatch's tests takes, and the columns printed centered.
DISPATCH_COLUMN_WEIGHTS = {"no": 7, "lab_code": 19, "sample_type": 20, "parameter": 24, "method": 17, "due": 13}
DISPATCH_CENTERED_COLUMNS = ("no", "due")
# The bindings of a handover record holding one line of text, by the key of their label.
HANDOVER_SCALAR_BINDINGS = {
    "record_number": "number",
    "request_code": "request",
    "handed_over_at": "handed_over_at",
    "handed_over_by": "handed_over_by",
    "received_by": "received_by",
}
# The bindings of a handover record holding tables, by the key of their label.
HANDOVER_BLOCK_BINDINGS = {"samples": "samples", "signatures": "signatures"}
# The bindings an available handover record template must hold; a laboratory leaves out any of the others.
HANDOVER_REQUIRED_BINDINGS = ("record_number", "samples", "signatures")
# The share of the page width each column of a handover record's samples takes, and the columns printed centered.
HANDOVER_COLUMN_WEIGHTS = {
    "no": 7,
    "sample": 18,
    "expected": 13,
    "actual": 11,
    "packaging": 17,
    "condition": 13,
    "note": 21,
}
HANDOVER_CENTERED_COLUMNS = ("no", "expected", "actual", "condition")
# A binding is a content control whose tag is the prefix followed by the binding's name, such as medilab:customer_name.
BINDING_TAG_PREFIX = "medilab:"
# Bindings holding one line of text, which a template may place inside a paragraph.
SCALAR_BINDINGS = (
    "report_number",
    "report_date",
    "request_code",
    "customer_name",
    "customer_address",
    "received_dates",
)
# Bindings holding paragraphs and tables, which a template places as paragraphs of their own.
BLOCK_BINDINGS = ("samples", "approvers", "report_signatures", "verification_qr")
# The block a report that replaces an issued one prints under its number, added to any template version.
REPLACEMENT_BINDING = "replacement_note"
# Every binding an available template version must hold.
REQUIRED_BINDINGS = SCALAR_BINDINGS + BLOCK_BINDINGS
# The labels the head of a test report prints its number and its test request's code under, in every language, as
# the laboratory's printed forms show them.
REPORT_NUMBER_LABEL = "Số/No"
REQUEST_CODE_LABEL = "Mã số/Code"
# Bindings filled when the PDF is prepared, from the reserved number, the day of preparation and the report's
# verification address; a draft leaves them empty.
ISSUE_BINDINGS = ("report_number", "report_date", "verification_qr")
# The statuses of a prepared PDF candidate: waiting for the lab head's review, replaced by a newer preparation or no
# longer matching its sources, or issued.
CANDIDATE_REVIEW = "review"
CANDIDATE_OBSOLETE = "obsolete"
CANDIDATE_ISSUED = "issued"
# How a candidate was made: prepared from a DOCX draft, rendered by Odoo's own report on an installation without
# ONLYOFFICE, or kept from a report issued before report templates existed.
CANDIDATE_PREPARED = "prepared"
CANDIDATE_BUILT_IN = "built_in"
CANDIDATE_MIGRATED = "migrated"
# Context key of the rendering of a report's PDF for review: it prints without the draft mark and the report's own
# signatures, as the issued PDF does.
CANDIDATE_PRINT_CONTEXT = "medilab_candidate_print"
# Context key of the sign button of a report: the id of the prepared PDF its signer reviewed, which the signature signs.
REVIEWED_CANDIDATE_CONTEXT = "medilab_reviewed_candidate_id"
# Context key of the code that generates a report's DOCX draft or fills its issue details, the only code that adds
# versions to the draft file.
REPORT_GENERATION_CONTEXT = "medilab_report_generation"
