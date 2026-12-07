"""Signing a test report. The person signs the prepared PDF they reviewed, so the assistant never opens the signing
dialog by itself: it checks what would refuse the signature, then has the report opened with its PDF under review,
where the person reviews it and signs from the report's own Sign button."""

from odoo.tools.translate import LazyTranslate

from odoo.addons.sol_assistant.constants.operations import TIER_SIGN
from odoo.addons.sol_assistant.operations.test_reports import CATEGORY, REPORT_ARGUMENTS, report_of
from odoo.addons.sol_assistant.services.operations import OperationRefused, assistant_operation
from odoo.addons.sol_assistant.services.parts.signing import signing_step
from odoo.addons.sol_assistant.services.summaries import change, fields_summary, selection_label
from odoo.addons.sol_laboratory.constants.models import MODEL_TEST_REPORT
from odoo.addons.sol_laboratory.models.testing.test_report import OPEN_STATUSES

# The signing step of a report opens the report with its PDF, never the signing dialog alone.
OPENS_DOCUMENT = "document"

_lt = LazyTranslate(__name__)


def report_to_sign(env, arguments):
    """The report and its prepared PDF, checked as the report's Sign button checks them before the code is asked."""
    report = report_of(env, arguments["report_id"])
    if report.status not in OPEN_STATUSES or not report.approval_can_sign:
        raise OperationRefused(env._("Report %s does not wait for your signature.", report.display_name))
    if report.digital_signing_pending:
        raise OperationRefused(env._("Report %s waits for its digital signature.", report.display_name))
    candidate = report._check_signable_candidate()
    return report, candidate


def sign_summary(env, arguments):
    report, _candidate = report_to_sign(env, arguments)
    return fields_summary(
        report,
        [
            change(env._("Test request"), "", report.sudo().request_id.code or ""),
            change(env._("Version"), "", str(report.version)),
            change(env._("Language"), "", selection_label(report, "language", report.language)),
            change(env._("Results"), "", str(len(report._mobile_detail()["results"]))),
        ],
    )


def signed(env, arguments, data):
    report = env[MODEL_TEST_REPORT].browse(data["id"])
    if not report.approval_can_sign:
        return env._("Report %s was signed.", report.display_name)
    return env._("Review the PDF of report %s on the report, then sign it there.", report.display_name)


@assistant_operation(
    "test_report.sign",
    "Sign one test report waiting for the person's signature. MediLab checks it and opens the report with its "
    "prepared PDF: the person reviews the PDF and signs from the report. Find the report with test_report.waiting "
    "first. Rejecting a report or withdrawing a signature is done on the report, not here.",
    REPORT_ARGUMENTS,
    TIER_SIGN,
    summary=sign_summary,
    label=_lt("Signing a test report"),
    done_label=_lt("Signed a test report"),
    records=lambda env, arguments, data: [env[MODEL_TEST_REPORT].browse(arguments["report_id"])],
    confirmation=signed,
    category=CATEGORY,
)
def sign_report(env, arguments):
    report, candidate = report_to_sign(env, arguments)
    return {**signing_step(env, report), "opens": OPENS_DOCUMENT, "candidate_id": candidate.id}
