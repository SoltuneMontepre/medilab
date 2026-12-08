"""The facts a record's chip shows under it in a list an answer gives, and its flag: at most FACTS_PER_CHIP labelled
facts, such as a result's parameter, value and who entered it when, and one flag for what needs attention, such as a
result outside its limit. They are read as the person, in their language, each time the chip is made, so they are
never older than the record; a type without facts here gives none."""

from odoo import fields
from odoo.exceptions import AccessError
from odoo.tools.misc import format_amount, format_date

from odoo.addons.sol_assistant.constants.records import FACTS_PER_CHIP
from odoo.addons.sol_assistant.services.confirmations import spoken_time
from odoo.addons.sol_assistant.services.parts.chips import (
    MODEL_PAYMENT,
    MODEL_SALE_ORDER,
    TONE_DANGER,
    TONE_WARNING,
)
from odoo.addons.sol_assistant.services.summaries import selection_label
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_SAMPLE,
    MODEL_TASK,
    MODEL_TEST_REPORT,
    MODEL_TEST_RESULT,
)
from odoo.addons.sol_laboratory.constants.tasks import FINAL_STATUSES


def record_facts(env, record):
    """The chip's `facts`, each a `label` and a `value`, and its `flag`, a `text` and a `tone`, as far as the person
    may read them; an empty dict for a type without facts or a record they may not read.

    record_facts(env, result)  # {"facts": [{"label": "Parameter", "value": "Lead (Pb)"},
    #   {"label": "Value", "value": "0.12 mg/kg"}, {"label": "Entered", "value": "Nguyễn Văn An, today at 09:40"}],
    #   "flag": {"text": "Outside the limit", "tone": "danger"}}
    """
    read = FACTS.get(record._name)
    record = record.with_env(env)
    if read is None or len(record) != 1:
        return {}
    try:
        if not record._filtered_access("read"):
            return {}
        facts, flag = read(env, record)
    except (AccessError, AttributeError, KeyError):
        return {}
    shown = [{"label": label, "value": value} for label, value in facts if value][:FACTS_PER_CHIP]
    return {**({"facts": shown} if shown else {}), **({"flag": {"text": flag[0], "tone": flag[1]}} if flag else {})}


def _when(env, value):
    return spoken_time(env, value) if value else ""


def _day(env, value):
    return format_date(env, value) if value else ""


def _result(env, result):
    entered = ", ".join(part for part in (result.sudo().entered_by_id.name, _when(env, result.entered_at)) if part)
    facts = [
        (env._("Parameter"), result.parameter_id.display_name),
        (env._("Value"), result._mobile_value()),
        (env._("Entered"), entered),
    ]
    if result._outside_limits():
        return facts, (env._("Outside the limit"), TONE_DANGER)
    if result.check_warning:
        return facts, (env._("Sent with a warning"), TONE_WARNING)
    return facts, None


def _task(env, task):
    facts = [
        (env._("Assignee"), task.sudo().assignee_id.name or task.sudo().department_id.display_name),
        (env._("Due"), _when(env, task.deadline)),
    ]
    late = task.deadline and task.status not in FINAL_STATUSES and task.deadline < fields.Datetime.now()
    return facts, (env._("Overdue"), TONE_DANGER) if late else None


def _order(env, order):
    facts = [
        (env._("Customer"), order.customer_id.name or order.partner_id.name),
        (env._("Total"), format_amount(env, order.amount_total or 0.0, order.currency_id)),
        (env._("Return"), _day(env, order.committed_date)),
    ]
    return facts, None


def _report(env, report):
    request = report.sudo().request_id
    customer = request.customer_id.display_name if env[MODEL_SAMPLE]._customer_visible() else ""
    facts = [
        (env._("Test request"), request.code),
        (env._("Customer"), customer),
        (env._("Issued"), _when(env, report.issued_at)),
    ]
    return facts, None


def _payment(env, payment):
    facts = [
        (env._("Method"), selection_label(payment, "method", payment.method)),
        (env._("Review"), selection_label(payment, "collection_review", payment.collection_review)),
    ]
    return facts, (env._("More than owed"), TONE_WARNING) if payment.exceeds_residual else None


def _sample(env, sample):
    facts = [
        (env._("Type"), sample.sample_type_id.display_name),
        (env._("Test request"), sample.request_id._filtered_access("read").code),
        (env._("Stored at"), sample.storage_location),
    ]
    if sample.missing_count:
        return facts, (env._("%s missing", sample.missing_count), TONE_WARNING)
    return facts, None


# The facts and flag of each type whose chips show them in a list.
FACTS = {
    MODEL_TEST_RESULT: _result,
    MODEL_TASK: _task,
    MODEL_SALE_ORDER: _order,
    MODEL_TEST_REPORT: _report,
    MODEL_PAYMENT: _payment,
    MODEL_SAMPLE: _sample,
}
