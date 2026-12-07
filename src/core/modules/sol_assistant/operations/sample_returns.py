"""The assistant's return of a sample's material to the customer, as the return's form records it: the extra samples
testing never used, or a retained sample once its retention period is over. What was returned and to whom are the
person's words, never filled in for them."""

from odoo.fields import Domain
from odoo.tools.translate import LazyTranslate

from odoo.addons.sol_assistant.constants.operations import LIST_LIMIT, TIER_CONFIRM, TIER_READ
from odoo.addons.sol_assistant.operations.machines import utc_time
from odoo.addons.sol_assistant.operations.samples import CATEGORY, sample_of, visible
from odoo.addons.sol_assistant.services.operations import OperationRefused, assistant_operation
from odoo.addons.sol_assistant.services.parts.summaries import with_warnings
from odoo.addons.sol_assistant.services.summaries import change, fields_summary, selection_label
from odoo.addons.sol_assistant.services.times import localized
from odoo.addons.sol_laboratory.constants.models import MODEL_SAMPLE, MODEL_SAMPLE_RETURN
from odoo.addons.sol_laboratory.models.sample_collection.sample_return import RETAINED

_lt = LazyTranslate(__name__)


def return_row(record):
    """A return as its list shows it."""
    return {
        "id": record.id,
        "sample_id": record.sample_id.id,
        "sample": record.sample_id.code or "",
        "returned": selection_label(record, "kind", record.kind),
        "what": record.description or "",
        "returned_at": utc_time(record.returned_at),
        "returned_by": visible(lambda: record.returned_by_id.name) or "",
        "returned_to": record.returned_to_name or "",
    }


@assistant_operation(
    "sample_return.list",
    "List what was returned of samples to customers, latest first, optionally of one sample: the sample, whether "
    "extra samples or the retained sample, what was handed back, when, by whom and to whom. Returns at most 50 with "
    "the count of all.",
    {
        "type": "object",
        "properties": {"sample_id": {"type": "integer", "description": "Only the returns of this sample"}},
        "additionalProperties": False,
    },
    TIER_READ,
    category=CATEGORY,
    label=_lt("Reading sample returns"),
    done_label=_lt("Read sample returns"),
    records=lambda env, arguments, data: [env[MODEL_SAMPLE].browse([row["sample_id"] for row in data["returns"]])],
)
def list_returns(env, arguments):
    returns = env[MODEL_SAMPLE_RETURN]
    domain = Domain("sample_id", "=", arguments["sample_id"]) if "sample_id" in arguments else Domain.TRUE
    found = returns.search(domain, limit=LIST_LIMIT)
    return localized(env, {"count": returns.search_count(domain), "returns": [return_row(item) for item in found]})


def returning(env, arguments):
    """The sample and what it can return now, refused as saving the return refuses it: a person who may not record
    returns, a retained sample before its retention period ends, a disposed or returned sample, or a sample that
    keeps no extra samples."""
    if not env[MODEL_SAMPLE_RETURN]._has_permission("create"):
        raise OperationRefused(env._("You may not record the return of a sample."))
    sample = sample_of(env, arguments)
    if not sample.returnable:
        if sample.status in ("disposed", "returned"):
            raise OperationRefused(env._("%s is no longer kept, so nothing of it can be returned.", sample.code))
        if sample.status == "retained":
            raise OperationRefused(
                env._(
                    "%s is retained; a retained sample is returned only once its retention period is over.", sample.code
                )
            )
        raise OperationRefused(env._("%s keeps no extra samples to return.", sample.code))
    if not arguments["what"].strip():
        raise OperationRefused(env._("Ask the person what was handed back."))
    if not arguments["returned_to"].strip():
        raise OperationRefused(env._("Ask the person who of the customer took it."))
    return sample, sample.returnable


def return_summary(env, arguments):
    sample, kind = returning(env, arguments)
    summary = fields_summary(
        sample,
        [
            change(env._("Returned"), "", selection_label(sample, "returnable", kind)),
            change(env._("What was returned"), "", arguments["what"].strip()),
            change(env._("Returned to"), "", arguments["returned_to"].strip()),
            kind == RETAINED
            and change(
                env._("Status"),
                selection_label(sample, "status", sample.status),
                selection_label(sample, "status", "returned"),
            ),
        ],
    )
    if kind != RETAINED:
        return with_warnings(summary, [env._("The sample's status does not change.")])
    return with_warnings(summary, [{"text": env._("A returned sample cannot be changed back."), "acknowledge": True}])


@assistant_operation(
    "sample.return",
    "Record that material of a sample was handed back to the customer: its extra samples, which leaves the sample "
    "as it is, or a retained sample once its retention period is over, which ends it as returned. Give what was "
    "handed back and the name of the customer's person who took it, as the person said them; MediLab records when "
    "and by whom.",
    {
        "type": "object",
        "properties": {
            "sample_id": {"type": "integer", "description": "The sample's id, from record.find or sample.list"},
            "what": {"type": "string", "description": "What was handed back, such as 1 extra 500 mL bottle"},
            "returned_to": {"type": "string", "description": "The name of the customer's person who took it"},
        },
        "required": ["sample_id", "what", "returned_to"],
        "additionalProperties": False,
    },
    TIER_CONFIRM,
    category=CATEGORY,
    summary=return_summary,
    label=_lt("Returning a sample"),
    done_label=_lt("Returned a sample"),
    records=lambda env, arguments, data: [env[MODEL_SAMPLE].browse(data["sample_id"])],
    confirmation=lambda env, arguments, data: env._(
        "The return of %(sample)s to %(person)s is recorded: %(what)s.",
        sample=data["sample"],
        person=data["returned_to"],
        what=data["what"],
    ),
)
def return_sample(env, arguments):
    sample, kind = returning(env, arguments)
    record = env[MODEL_SAMPLE_RETURN].create(
        {
            "sample_id": sample.id,
            "kind": kind,
            "description": arguments["what"].strip(),
            "returned_to_name": arguments["returned_to"].strip(),
        }
    )
    return localized(env, return_row(record))
