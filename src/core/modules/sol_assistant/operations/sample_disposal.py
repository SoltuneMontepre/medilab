"""The assistant's disposal of a sample, through the sample's Dispose button: a sample that is not kept, whose
retention is over or whose test request was cancelled, by its disposal method. Disposal cannot be undone, so it
always asks first."""

from odoo.tools.translate import LazyTranslate

from odoo.addons.sol_assistant.constants.operations import TIER_CONFIRM
from odoo.addons.sol_assistant.operations.samples import CATEGORY, sample_detail, sample_of
from odoo.addons.sol_assistant.services.operations import OperationRefused, assistant_operation
from odoo.addons.sol_assistant.services.parts.summaries import with_warnings
from odoo.addons.sol_assistant.services.summaries import change, fields_summary, selection_label
from odoo.addons.sol_assistant.services.times import localized
from odoo.addons.sol_laboratory.constants.models import MODEL_SAMPLE

_lt = LazyTranslate(__name__)

# The model methods and fields the handlers rely on, which the assistant's self-check looks for.
USES = [
    *((MODEL_SAMPLE, name) for name in ("action_dispose", "_disposal_allowed", "disposal_note")),
]


def disposable(env, arguments):
    """The sample the person disposes of and the method it is disposed of by: the one the person gave, else the
    sample's, else its sample type's. Refused as the Dispose button refuses it: a person who may not edit the
    sample, a disposed sample, a kept sample before its retention ends, or no method anywhere."""
    sample = sample_of(env, arguments)
    if not sample._filtered_access("write"):
        raise OperationRefused(env._("You may not dispose of %s.", sample.code))
    if sample.status == "disposed":
        raise OperationRefused(
            env._("%s is already disposed of; a disposed sample is not disposed of again.", sample.code)
        )
    if not sample._disposal_allowed():
        raise OperationRefused(
            env._(
                "%s cannot be disposed of yet: only a sample that is not kept, whose retention is over or whose "
                "test request was cancelled is.",
                sample.code,
            )
        )
    method = (arguments.get("method") or "").strip() or sample.disposal_note or sample.sample_type_id.disposal_method
    if not method:
        raise OperationRefused(
            env._(
                "%s has no disposal method, on the sample or on its sample type; ask the person how it is disposed of.",
                sample.code,
            )
        )
    return sample, method


def dispose_summary(env, arguments):
    sample, method = disposable(env, arguments)
    summary = fields_summary(
        sample,
        [
            change(
                env._("Status"),
                selection_label(sample, "status", sample.status),
                selection_label(sample, "status", "disposed"),
            ),
            change(env._("Disposal method"), "", method),
        ],
    )
    return with_warnings(summary, [{"text": env._("A disposed sample cannot be changed back."), "acknowledge": True}])


@assistant_operation(
    "sample.dispose",
    "Record that a sample was disposed of, as its Dispose button does: when, by whom and by which method, the one "
    "the person names, else the sample's, else its sample type's. Only a sample that is not kept, whose retention "
    "is over or whose test request was cancelled; it cannot be undone, and its retention task ends.",
    {
        "type": "object",
        "properties": {
            "sample_id": {"type": "integer", "description": "The sample's id, from record.find or sample.list"},
            "method": {"type": "string", "description": "How it was disposed of, when the person says another method"},
        },
        "required": ["sample_id"],
        "additionalProperties": False,
    },
    TIER_CONFIRM,
    category=CATEGORY,
    summary=dispose_summary,
    label=_lt("Disposing of a sample"),
    done_label=_lt("Disposed of a sample"),
    records=lambda env, arguments, data: [env[MODEL_SAMPLE].browse(data["id"])],
    confirmation=lambda env, arguments, data: env._(
        "%(sample)s is disposed of: %(method)s.", sample=data["code"], method=data["retention"]["disposal_method"]
    ),
)
def dispose_sample(env, arguments):
    sample, _method = disposable(env, arguments)
    sample.action_dispose((arguments.get("method") or "").strip() or None)
    return localized(env, sample_detail(sample))
