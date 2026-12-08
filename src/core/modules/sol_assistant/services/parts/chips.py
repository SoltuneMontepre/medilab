"""What a record's chip is made of beside its status: its code, which for a task says what the task is about, its
name when it has no code of its own, the tone of its status, by what the status means as the list views colour it, and
one short fact that tells two records apart in a choice, from what the person may see."""

from odoo import fields
from odoo.exceptions import AccessError
from odoo.tools.misc import format_amount, format_date

from odoo.addons.sol_assistant.constants.records import STATUS_FIELDS
from odoo.addons.sol_assistant.services.confirmations import spoken_time
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_CHANGE_REQUEST,
    MODEL_MACHINE,
    MODEL_MACHINE_BOOKING,
    MODEL_PERSON,
    MODEL_PLAN_REVISION,
    MODEL_SAMPLE,
    MODEL_SAMPLE_TEST,
    MODEL_TASK,
    MODEL_TEST_REPORT,
    MODEL_TEST_REQUEST,
    MODEL_TEST_RESULT,
)
from odoo.addons.sol_laboratory.services.document_code import document_code

# The tones of a status: it waits for someone, the work moves, it is finished, it stopped, or anything else.
TONE_WARNING = "warning"
TONE_INFO = "info"
TONE_SUCCESS = "success"
TONE_DANGER = "danger"
TONE_MUTED = "muted"

# E-commerce's documents, named by their model since the assistant does not depend on E-commerce.
MODEL_SALE_ORDER = "sale.order"
MODEL_PAYMENT = "account.payment"
MODEL_CANCELLATION_REQUEST = "medilab.cancellation.request"
MODEL_PRIORITY_REVIEW = "medilab.priority.review"

# What a status means whatever its document type, for the types that have no table of their own.
STATUS_TONES = {
    TONE_WARNING: (
        "open",
        "waiting",
        "pending",
        "proposed",
        "requested",
        "awaiting_approval",
        "result_entered",
        "on_hold",
        "expected",
        "pending_signing",
        "signing",
        "held_back",
    ),
    TONE_INFO: ("assigned", "in_progress", "scheduled", "testing", "outsourced", "confirmed", "collecting", "review"),
    TONE_SUCCESS: (
        "done",
        "approved",
        "signed",
        "sent",
        "completed",
        "delivered",
        "issued",
        "reported",
        "applied",
        "received",
        "retained",
    ),
    TONE_DANGER: ("cancelled", "cancel", "rejected", "refused", "failed", "declined", "expired", "conflict", "overrun"),
}
TONE_OF = {status: tone for tone, statuses in STATUS_TONES.items() for status in statuses}
# The statuses a document type's own list view colours differently from the table above.
MODEL_TONES = {
    MODEL_SAMPLE: {
        "received": TONE_INFO,
        "in_department": TONE_INFO,
        "delivering": TONE_WARNING,
    },
    MODEL_TEST_REQUEST: {"sample_received": TONE_INFO},
    MODEL_TEST_REPORT: {"draft": TONE_INFO},
    MODEL_CHANGE_REQUEST: {"approved": TONE_INFO},
    MODEL_PLAN_REVISION: {"cancelled": TONE_MUTED},
    MODEL_MACHINE: {"in_use": TONE_SUCCESS, "maintenance": TONE_WARNING, "under_repair": TONE_WARNING},
    MODEL_SALE_ORDER: {"sent": TONE_INFO, "sale": TONE_SUCCESS},
    MODEL_PRIORITY_REVIEW: {"cancelled": TONE_MUTED},
    "medilab.subcontract.dispatch": {"draft": TONE_WARNING, "sent": TONE_INFO},
    "medilab.handover.record": {"draft": TONE_WARNING},
}


def tone_of(model, status):
    """The tone of a status of a document type, by what the status means alone. Whether a record is overdue is not
    its status: the panel colours every mention of a status by its tone, so a late task must not turn "Assigned" red.

    tone_of("medilab.task", "open")  # "warning"
    tone_of("medilab.task", "assigned")  # "info"
    tone_of("medilab.change.request", "approved")  # "info", as its list shows it until it is applied
    """
    return MODEL_TONES.get(model, {}).get(status) or TONE_OF.get(status, TONE_MUTED)


def status_tone(record):
    """The tone of the record's status as its chip shows it: warning while it waits, info while the work moves,
    success once done, danger when it stopped, muted otherwise or when it has no status.

    status_tone(task)  # "warning" for an open task in a queue, "info" for an assigned one
    """
    name = next((name for name in STATUS_FIELDS if name in record._fields), None)
    return tone_of(record._name, record[name]) if name else TONE_MUTED


def task_subject(task):
    """What tells a task from the others of its document, whose code they share: the parameter of the test it is
    about, and for any task but the testing itself its type, such as a review. The parameter is read as the task
    gives it or as the person reads the task's document; a task of another document says its type alone.

    task_subject(testing_task)  # "Cadmium (Cd)"
    task_subject(collection_task)  # "Sample collection"
    """
    parameter = task._parameter()
    if parameter:
        return parameter.display_name or ""
    kind = task.type_id.name or ""
    if not task.document_model:
        return kind
    try:
        document = task.env[task.document_model].browse(task.document_id)
        if task.document_model == MODEL_TEST_RESULT:
            document = document.sample_test_id
        if document._name == MODEL_SAMPLE_TEST:
            parameter = document.parameter_id.display_name
    except (AccessError, KeyError):
        parameter = ""
    return " · ".join(part for part in (parameter, kind) if part)


def chip_code(record):
    """The code a chip shows and a sentence names a record by: its document code, and for a task that code with
    what the task is about, since the tasks of one document share its code. Empty when the record has no code.

    chip_code(sample)  # "PTN.26.12.0126"
    chip_code(testing_task)  # "PTN.26.12.0126 · Cadmium (Cd)"
    chip_code(review_task)  # "PTN.26.12.0126 · Cadmium (Cd) · Review result"
    """
    code = document_code(record)
    if record._name != MODEL_TASK or not code:
        return code
    subject = task_subject(record)
    return f"{code} · {subject}" if subject else code


def detail_of(env, record):
    """The fact of each document type that tells two of its records apart."""
    if record._name == MODEL_PERSON:
        return record.team_id.name or record.department_id.name
    if record._name == MODEL_TASK:
        return record.deadline and env._("due %s", spoken_time(env, record.deadline))
    if record._name == MODEL_SAMPLE_TEST:
        return record.parameter_id.name
    if record._name == MODEL_TEST_RESULT:
        return record.sample_test_id.parameter_id.name
    if record._name == MODEL_SAMPLE:
        return record.sample_type_id.name
    if record._name == MODEL_MACHINE:
        return record.location_id.display_name
    if record._name == MODEL_MACHINE_BOOKING:
        return record.starts_at and spoken_time(env, record.starts_at)
    if record._name == MODEL_SALE_ORDER:
        return record.customer_id.name or record.partner_id.name
    if record._name in (MODEL_TEST_REQUEST, MODEL_TEST_REPORT):
        return record.committed_date and env._("return %s", fields.Date.to_string(record.committed_date))
    return ""


def payment_name(env, payment):
    """A payment as people name it, since it has no code: its amount, its customer and the day it was received, with
    its order's number where the person may read the order.

    payment_name(env, payment)  # "100,000 ₫ from Công ty TNHH Nước Uống Sạch on 12/05/2026, order S00036"
    """
    order = (payment.payment_request_id.order_id or payment.invoice_ids.order_id[:1])._filtered_access("read")
    moment = payment.received_at or payment.create_date
    values = {
        "amount": format_amount(env, payment.amount, payment.currency_id),
        "customer": order.customer_id.name or payment.partner_id.commercial_partner_id.name or "",
        "day": format_date(env, fields.Datetime.context_timestamp(payment, moment).date()) if moment else "",
    }
    if order:
        return env._("%(amount)s from %(customer)s on %(day)s, order %(order)s", order=order.name, **values)
    return env._("%(amount)s from %(customer)s on %(day)s", **values)


def name_of(env, record):
    """The name of a record that has no code of its own and whose own name would be another document's."""
    if record._name == MODEL_PAYMENT:
        return payment_name(env, record)
    if record._name == MODEL_CANCELLATION_REQUEST:
        return env._("Cancellation request of order %s", record.order_id.name)
    if record._name == MODEL_PRIORITY_REVIEW:
        return env._("Priority review of order %s", record.order_name)
    return record.display_name


def chip_name(env, record):
    """The name a chip shows and an answer gives a record, read as the person; empty when they may not read it."""
    record = record.with_env(env)
    try:
        return name_of(env, record) or ""
    except (AccessError, AttributeError, KeyError):
        return ""


def detail(env, record):
    """One short fact that tells the record from another of its kind in a choice, in the person's language: a
    person's team or department, a task's deadline, a sample test's parameter, a sample's type, a machine's place, a
    booking's start, an order's customer. It is read as the person, so a record or a field they may not read gives
    nothing: a tester never reads a sample's customer here, nor Sales a machine, a tester or a time of day. Empty
    when the type has no such fact.

    detail(env, person)  # "Chemistry"
    detail(env, task)  # "due tomorrow at 10:00"
    """
    record = record.with_env(env)
    try:
        if len(record) != 1 or not record._filtered_access("read"):
            return ""
        return detail_of(env, record) or ""
    except (AccessError, AttributeError, KeyError):
        return ""
