"""The assistant's check of whether the laboratory can test a parameter, a way of testing, a method or a scope line
now, and what is missing: the answer of Can be performed of an order's feasibility check, given for each way of testing
and sample type without an order. The rules are the laboratory's own; this only asks them. A person without Laboratory
work, such as Sales, is told what is missing as the feasibility check tells Sales, never a machine, a tester or a
department."""

from odoo.tools.translate import LazyTranslate

from odoo.addons.sol_assistant.constants.operations import LIST_LIMIT, TIER_READ
from odoo.addons.sol_assistant.services.document_reads import find_any
from odoo.addons.sol_assistant.services.operations import OperationRefused, assistant_operation
from odoo.addons.sol_assistant.services.read_specs import MASTER_DATA, laboratory_work
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_ACCREDITATION_SCOPE_LINE,
    MODEL_PARAMETER_METHOD,
    MODEL_SAMPLE_TYPE,
    MODEL_TEST_PARAMETER,
    MODEL_TEST_REQUEST,
    MODEL_TESTING_METHOD,
)

_lt = LazyTranslate(__name__)

# What the check is asked about, each by the id of its record.
TARGETS = ("parameter_id", "way_id", "method_id", "scope_line_id")

# The methods and fields of the models this file calls, which the assistant's self-check finds on the models.
USES = [
    *(
        (MODEL_PARAMETER_METHOD, name)
        for name in (
            "parameter_id",
            "method_id",
            "subcontractor_id",
            "applicability_ids.sample_type_id",
            "applicability_ids.is_accredited",
            "_unavailable_reasons",
            "_blocked_reason",
            "_applicability",
        )
    ),
    *((MODEL_ACCREDITATION_SCOPE_LINE, name) for name in ("method_id", "parameter_ids", "sample_type_ids")),
    *(
        (MODEL_TEST_REQUEST, name)
        for name in ("_feasibility_reason_text", "_feasibility_cause_text", "_unmarked_count")
    ),
]


def named(record):
    return {"id": record.id, "name": record.display_name} if record else None


def active_ways(env, domain):
    return env[MODEL_PARAMETER_METHOD].search(domain)


def targets(env, arguments):
    """The ways of testing and sample types the check is asked about, what it is about, and what is missing before any
    way can be checked: a parameter without an active way, or a scope line's parameter without one by its method."""
    given = [name for name in TARGETS if arguments.get(name)]
    if len(given) != 1:
        raise OperationRefused(env._("Give exactly one of a parameter, a way of testing, a method or a scope line."))
    target = given[0]
    sample_type = (
        find_any(env, MODEL_SAMPLE_TYPE, arguments["sample_type_id"]) if arguments.get("sample_type_id") else None
    )
    missing = []
    if target == "way_id":
        record = find_any(env, MODEL_PARAMETER_METHOD, arguments["way_id"])
        ways, sample_types = record, None
    elif target == "parameter_id":
        record = find_any(env, MODEL_TEST_PARAMETER, arguments["parameter_id"])
        ways, sample_types = active_ways(env, [("parameter_id", "=", record.id)]), None
        if not ways:
            missing.append(env._("%s has no active way of testing.", record.display_name))
    elif target == "method_id":
        record = find_any(env, MODEL_TESTING_METHOD, arguments["method_id"])
        ways, sample_types = active_ways(env, [("method_id", "=", record.id)]), None
        if not ways:
            missing.append(env._("No active way of testing uses %s.", record.display_name))
    else:
        record = find_any(env, MODEL_ACCREDITATION_SCOPE_LINE, arguments["scope_line_id"])
        ways = active_ways(
            env, [("method_id", "=", record.method_id.id), ("parameter_id", "in", record.parameter_ids.ids)]
        )
        sample_types = record.sample_type_ids
        missing += [
            env._(
                "%(parameter)s has no active way of testing by %(method)s.",
                parameter=parameter.display_name,
                method=record.method_id.display_name,
            )
            for parameter in record.parameter_ids - ways.parameter_id
        ]
    pairs = way_pairs(ways, sample_type, sample_types)
    return {"model": record._name, "id": record.id, "name": record.display_name}, pairs, missing


def way_pairs(ways, sample_type, sample_types):
    """Each way with the sample type it is checked on: the one asked about, else each sample type it applies to, or a
    scope line's, or none when it has none."""
    pairs = []
    for way in ways:
        if sample_type is not None:
            pairs.append((way, sample_type))
            continue
        types = sample_types if sample_types is not None else way.applicability_ids.sample_type_id
        pairs += [(way, kind) for kind in types] or [(way, None)]
    return pairs


def check(env, way, sample_type, staff):
    """Whether the way can be performed now on the sample type, why not, whether it is offered on a quotation and
    whether its results print with the accreditation mark, by the laboratory's own checks."""
    requests = env[MODEL_TEST_REQUEST]
    reasons = way._unavailable_reasons(sample_type)
    answer = {
        "way": named(way),
        "sample_type": named(sample_type),
        "can_be_performed": not reasons,
    }
    if staff:
        answer["reasons"] = [{"reason": reason, "cause": cause, "what": message} for reason, cause, message in reasons]
    else:
        answer["reasons"] = [
            {"reason": requests._feasibility_reason_text(reason), "what": requests._feasibility_cause_text(cause)}
            for reason, cause, _message in reasons
        ]
    if sample_type is not None:
        blocked = way._blocked_reason(sample_type)
        answer["offered"] = not blocked
        if staff and blocked:
            answer["not_offered_because"] = blocked
        if not way.subcontractor_id:
            answer["accredited"] = bool(way._applicability(sample_type).is_accredited)
        answer["printed_with_mark"] = not requests._unmarked_count([(way.id, way, sample_type)])
    return answer


@assistant_operation(
    "readiness.check",
    "Whether the laboratory can test now, and what is missing, for one of: a test parameter (each of its active ways "
    "of testing), a way of testing, a testing method (each active way that uses it) or an accreditation scope line "
    "(each of its parameters by its method, on its sample types). Each way is checked on the given sample type, else "
    "on each it applies to. For each it answers whether it can be performed and why not (no usable machine, nobody "
    "authorized, no duration, not applicable to the sample type, subcontractor unavailable), whether it is offered on "
    "a quotation, whether it is accredited on the sample type and whether its results print with the accreditation "
    "mark; an in-house way that is accredited but printed without the mark has an expired registration or designation. "
    "Overall it can be performed when every parameter checked has a way that can. Answers come from the same checks "
    "as an order's Can be performed.",
    {
        "type": "object",
        "properties": {
            "parameter_id": {"type": "integer", "description": "A test parameter's id"},
            "way_id": {"type": "integer", "description": "A way of testing's id"},
            "method_id": {"type": "integer", "description": "A testing method's id"},
            "scope_line_id": {"type": "integer", "description": "An accreditation scope line's id"},
            "sample_type_id": {"type": "integer", "description": "Check on this sample type only"},
        },
        "additionalProperties": False,
    },
    TIER_READ,
    category=MASTER_DATA,
    label=_lt("Checking whether it can be tested"),
    done_label=_lt("Checked whether it can be tested"),
    available=lambda env: env[MODEL_PARAMETER_METHOD].has_access("read"),
    records=lambda env, arguments, data: [env[data["about"]["model"]].browse(data["about"]["id"])],
)
def readiness_check(env, arguments):
    about, pairs, missing = targets(env, arguments)
    staff = laboratory_work(env)
    checks = [check(env, way, sample_type, staff) for way, sample_type in pairs]
    performed = {way.parameter_id for (way, _sample_type), item in zip(pairs, checks) if item["can_be_performed"]}
    parameters = {way.parameter_id for way, _sample_type in pairs}
    return {
        "about": about,
        "can_be_performed": bool(pairs) and not missing and parameters <= performed,
        "missing": missing,
        "count": len(pairs),
        "checks": checks[:LIST_LIMIT],
    }
