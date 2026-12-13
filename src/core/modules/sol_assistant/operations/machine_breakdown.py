"""Reporting a machine's breakdown, as its form records one: a repair service with what happened and, when the person
says until when, its downtime, and the machine set under repair. Both are the saves the machine's form and its service
list make, as the person, so MediLab's permissions decide who may and MediLab returns the bookings to the plan."""

from odoo import fields
from odoo.tools.translate import LazyTranslate

from odoo.addons.sol_assistant.constants.operations import TIER_CONFIRM
from odoo.addons.sol_assistant.operations.bookings import CATEGORY
from odoo.addons.sol_assistant.operations.sample_tests import local_utc
from odoo.addons.sol_assistant.services.confirmations import spoken_time
from odoo.addons.sol_assistant.services.operations import OperationRefused, assistant_operation, find_readable
from odoo.addons.sol_assistant.services.read_specs import laboratory_work
from odoo.addons.sol_assistant.services.summaries import change, fields_summary, selection_label
from odoo.addons.sol_laboratory.constants.models import MODEL_MACHINE, MODEL_MACHINE_SERVICE

_lt = LazyTranslate(__name__)

# The model methods and fields these operations rely on.
USES = [
    (MODEL_MACHINE, "status"),
    *((MODEL_MACHINE_SERVICE, name) for name in ("machine_id", "kind", "note", "downtime_start", "downtime_end")),
]


def may_report(env):
    """Whether the person works in the laboratory and may both change a machine and record its service."""
    return (
        laboratory_work(env)
        and env[MODEL_MACHINE].has_access("write")
        and env[MODEL_MACHINE_SERVICE].has_access("create")
    )


def breakdown(env, arguments):
    """The machine in use, the repair record's values and the downtime the person gave, if any."""
    machine = find_readable(env, MODEL_MACHINE, arguments["machine_id"])
    if machine.status != "in_use":
        raise OperationRefused(
            env._(
                "%(machine)s is already %(status)s; record its service with machine_service.create.",
                machine=machine.display_name,
                status=selection_label(machine, "status", machine.status).lower(),
            )
        )
    note = arguments["note"].strip()
    if not note:
        raise OperationRefused(env._("Ask the person what happened to the machine."))
    since = local_utc(env, arguments["since"], env._("The start")) if arguments.get("since") else fields.Datetime.now()
    until = arguments.get("until") and local_utc(env, arguments["until"], env._("The end"))
    if until and until <= since:
        raise OperationRefused(env._("The machine must be back after it broke down."))
    values = {"machine_id": machine.id, "kind": "repair", "note": note}
    if until:
        values |= {"downtime_start": since, "downtime_end": until}
    return machine, values


def breakdown_summary(env, arguments):
    machine, values = breakdown(env, arguments)
    return fields_summary(
        machine,
        [
            change(
                env._("Status"),
                selection_label(machine, "status", machine.status),
                selection_label(machine, "status", "under_repair"),
            ),
            change(env._("Service"), "", env._("Repair")),
            change(env._("What happened"), "", values["note"]),
            values.get("downtime_start")
            and change(
                env._("Out of use"),
                "",
                f"{spoken_time(env, values['downtime_start'])} – {spoken_time(env, values['downtime_end'])}",
            ),
        ],
    )


@assistant_operation(
    "machine.report_breakdown",
    "Report that a machine broke down: record a repair with what happened, its downtime when the person says from "
    "and until when, and set the machine under repair, as its form and its service list save them. MediLab returns "
    "the machine's not-started bookings to the plan. Give the machine from record.find; a time is never guessed. "
    "When the repair is done, record it with machine_service.update and the machine's return with machine.update.",
    {
        "type": "object",
        "properties": {
            "machine_id": {"type": "integer", "description": "The machine's id, from record.find"},
            "note": {"type": "string", "description": "What happened, as the person wrote it"},
            "since": {
                "type": "string",
                "description": "When it broke down, YYYY-MM-DD HH:MM in the person's time zone; now when left out",
            },
            "until": {
                "type": "string",
                "description": "Until when it is out of use, YYYY-MM-DD HH:MM in the person's time zone, only when the "
                "person said",
            },
        },
        "required": ["machine_id", "note"],
        "additionalProperties": False,
    },
    TIER_CONFIRM,
    summary=breakdown_summary,
    label=_lt("Reporting a breakdown"),
    done_label=_lt("Reported a breakdown"),
    available=may_report,
    records=lambda env, arguments, data: [
        env[MODEL_MACHINE].browse(data["id"]),
        env[MODEL_MACHINE_SERVICE].browse(data["service_id"]),
    ],
    confirmation=lambda env, arguments, data: env._(
        "%s is under repair and the breakdown is recorded.", env[MODEL_MACHINE].browse(data["id"]).display_name
    ),
    category=CATEGORY,
)
def report_breakdown(env, arguments):
    machine, values = breakdown(env, arguments)
    service = env[MODEL_MACHINE_SERVICE].create(values)
    machine.write({"status": "under_repair"})
    return {"id": machine.id, "service_id": service.id, "status": selection_label(machine, "status", machine.status)}
