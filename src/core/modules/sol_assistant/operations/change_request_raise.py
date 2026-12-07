"""Raising a change request on a signed result or an issued report, through the method the Request Change wizard
calls. What to change and why are the person's own words, shown on the card as written; a corrected value is never
worded for them. A result printed on an issued report joins that report's change request by itself."""

from odoo.tools.translate import LazyTranslate

from odoo.addons.sol_assistant.constants.operations import TIER_CONFIRM
from odoo.addons.sol_assistant.operations.change_requests import CATEGORY
from odoo.addons.sol_assistant.operations.sample_tests import me
from odoo.addons.sol_assistant.services.operations import OperationRefused, assistant_operation, find_readable
from odoo.addons.sol_assistant.services.summaries import change, fields_summary
from odoo.addons.sol_laboratory.constants.approvals import PURPOSE_CHANGE_REQUEST, STATE_APPROVED, STATE_REQUESTED
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_CHANGE_REQUEST,
    MODEL_CHANGE_REQUEST_RAISE,
    MODEL_TEST_REPORT,
    MODEL_TEST_RESULT,
)

WORDS = {
    "requested_change": {"type": "string", "description": "What to change, in the person's own words"},
    "reason": {"type": "string", "description": "Why the change is needed, in the person's own words"},
}

_lt = LazyTranslate(__name__)


def document_to_change(env, model, document_id, arguments):
    """The document and the words, checked as raising the request checks them, so no card offers what would be
    refused."""
    document = find_readable(env, model, document_id)
    if not me(env):
        raise OperationRefused(env._("Only a person can raise a change request."))
    if not arguments["requested_change"].strip() or not arguments["reason"].strip():
        raise OperationRefused(env._("Say what to change and why."))
    document._check_permission(document._change_request_action())
    if not document.sudo()._change_request_open():
        raise OperationRefused(env._("A change request is raised only on a document whose process is completed."))
    if not document._approval_chain(PURPOSE_CHANGE_REQUEST):
        raise OperationRefused(env._("This document type has no change-request chain."))
    open_request = env[MODEL_CHANGE_REQUEST].sudo().search_count(
        [
            ("document_model", "=", model),
            ("document_id", "=", document.id),
            ("status", "in", (STATE_REQUESTED, STATE_APPROVED)),
        ],
        limit=1,
    )
    if open_request:
        raise OperationRefused(env._("%s already has an open change request.", document.sudo().display_name))
    return document


def raise_summary(env, model, key, arguments):
    document = document_to_change(env, model, arguments[key], arguments)
    return fields_summary(
        document,
        [
            change(env._("Change"), "", arguments["requested_change"].strip()),
            change(env._("Reason"), "", arguments["reason"].strip()),
        ],
    )


def raise_request(env, model, key, arguments):
    document = document_to_change(env, model, arguments[key], arguments)
    wizard = env[MODEL_CHANGE_REQUEST_RAISE].create(
        {
            "document_model": model,
            "document_id": document.id,
            "requested_change": arguments["requested_change"].strip(),
            "reason": arguments["reason"].strip(),
        }
    )
    request = env[MODEL_CHANGE_REQUEST].browse(wizard.action_raise()["res_id"])
    return request._mobile_detail()


def raised(env, arguments, data):
    request = env[MODEL_CHANGE_REQUEST].browse(data["id"])
    report_request = request.report_change_request_id._filtered_access("read")
    if report_request:
        return env._(
            "Change request %(code)s was raised and joined the report's change request %(report)s.",
            code=request.code,
            report=report_request.code,
        )
    return env._("Change request %s was raised and waits for approval.", request.code)


def raised_request(env, arguments, data):
    return [env[MODEL_CHANGE_REQUEST].browse(data["id"])]


@assistant_operation(
    "result.request_change",
    "Raise a change request on an approved result, with what to change and why in the person's own words; ask for "
    "both when one is missing, and never word a corrected value for them. Once approved, a new version of the result "
    "waits in its department to be corrected and sent again. A result printed on an issued report joins the report's "
    "change request. Find the result with sample_test.read first.",
    {
        "type": "object",
        "properties": {
            "result_id": {"type": "integer", "description": "The approved result, from sample_test.read"},
            **WORDS,
        },
        "required": ["result_id", "requested_change", "reason"],
        "additionalProperties": False,
    },
    TIER_CONFIRM,
    summary=lambda env, arguments: raise_summary(env, MODEL_TEST_RESULT, "result_id", arguments),
    label=_lt("Requesting a change to a result"),
    done_label=_lt("Requested a change to a result"),
    records=raised_request,
    confirmation=raised,
    category=CATEGORY,
)
def request_result_change(env, arguments):
    return raise_request(env, MODEL_TEST_RESULT, "result_id", arguments)


@assistant_operation(
    "test_report.request_change",
    "Raise a change request on an issued or sent test report, with what to change and why in the person's own words; "
    "ask for both when one is missing. Only those who deliver reports raise one. Once approved and its results are "
    "approved, a replacement report is prepared for the Lab Head's signature.",
    {
        "type": "object",
        "properties": {
            "report_id": {"type": "integer", "description": "The report, from test_report.read or record.find"},
            **WORDS,
        },
        "required": ["report_id", "requested_change", "reason"],
        "additionalProperties": False,
    },
    TIER_CONFIRM,
    summary=lambda env, arguments: raise_summary(env, MODEL_TEST_REPORT, "report_id", arguments),
    label=_lt("Requesting a change to a test report"),
    done_label=_lt("Requested a change to a test report"),
    available=lambda env: env[MODEL_TEST_REPORT]._has_permission("deliver"),
    records=raised_request,
    confirmation=raised,
    category=CATEGORY,
)
def request_report_change(env, arguments):
    return raise_request(env, MODEL_TEST_REPORT, "report_id", arguments)
