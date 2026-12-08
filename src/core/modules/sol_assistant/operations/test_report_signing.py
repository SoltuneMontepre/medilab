"""Signing a test report. The person signs the prepared PDF they reviewed, so the assistant never opens the signing
dialog by itself: it checks what would refuse the signature, then has the report opened with its PDF under review,
where the person reviews it and signs from the report's own Sign button."""

from odoo.tools.translate import LazyTranslate

from odoo.addons.sol_assistant.constants.operations import TIER_SIGN
from odoo.addons.sol_assistant.operations.next_steps import signer_steps, task_steps, with_next
from odoo.addons.sol_assistant.operations.test_reports import (
    CATEGORY,
    REPORT_ARGUMENTS,
    SIGNING_RETRYING,
    report_of,
    signing_state,
)
from odoo.addons.sol_assistant.services.operations import OperationRefused, assistant_operation
from odoo.addons.sol_assistant.services.parts.signing import signing_answer
from odoo.addons.sol_assistant.services.summaries import change, fields_summary, selection_label
from odoo.addons.sol_laboratory.constants.models import MODEL_TEST_REPORT
from odoo.addons.sol_laboratory.models.testing.test_report import OPEN_STATUSES

# The signing step of a report opens the report with its PDF, never the signing dialog alone.
OPENS_DOCUMENT = "document"

_lt = LazyTranslate(__name__)

# The model methods and fields this operation relies on.
USES = [
    (MODEL_TEST_REPORT, "approval_can_sign"),
    (MODEL_TEST_REPORT, "digital_signing_pending"),
    (MODEL_TEST_REPORT, "_check_signable_candidate"),
    (MODEL_TEST_REPORT, "_mobile_detail"),
    (MODEL_TEST_REPORT, "request_id"),
    (MODEL_TEST_REPORT, "version"),
    (MODEL_TEST_REPORT, "language"),
    (MODEL_TEST_REPORT, "status"),
]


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
    """What the report's signature led to, read back from the report: issued only once its PDF is stored, and while
    its digitally signed PDF is not, whether MediLab still retries it by itself."""
    report = env[MODEL_TEST_REPORT].browse(data["id"])
    name = report.display_name
    state = signing_state(report)
    if state["issued"]:
        return with_next(env, env._("Report %s was signed and issued.", name), [report], task_steps(env, report))
    if state["approved"] and state["digital_signing"] == SIGNING_RETRYING:
        text = env._(
            "Report %s is approved and waits for its digital signature, which MediLab retries by itself. It is not "
            "issued until the signed PDF is stored.",
            name,
        )
        return with_next(env, text, [report], [])
    if state["approved"]:
        text = env._(
            "Report %s is approved, but its digital signature stopped retrying, so it is not issued. Use Retry Digital "
            "Signing on the report, or turn to the administrator.",
            name,
        )
        return with_next(env, text, [report], [])
    if report.approval_can_sign:
        return env._("Review the PDF of report %s on the report, then sign it there.", name)
    if report.status != "signing":
        return env._("Report %s is not signed.", name)
    steps = signer_steps(env, [(report, env._("Sign report %s", name))])
    return with_next(env, env._("Report %s was signed and waits for its next signature.", name), [report], steps)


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
    return {**signing_answer(env, report), "opens": OPENS_DOCUMENT, "candidate_id": candidate.id}
