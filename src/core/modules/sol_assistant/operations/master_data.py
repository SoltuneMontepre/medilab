"""The assistant's reads of the chain of master data a test rests on, following its links both ways: a certificate and
its scope, a testing method and what uses it, a parameter and its ways of testing, a machine and the methods it runs,
and a person's authorizations. Each answer has a fixed shape. A person without Laboratory work, such as Sales, is
never given a machine or a tester."""

from odoo import fields
from odoo.tools.translate import LazyTranslate

from odoo.addons.sol_assistant.constants.operations import TIER_READ
from odoo.addons.sol_assistant.services.document_reads import find_any
from odoo.addons.sol_assistant.services.operations import assistant_operation
from odoo.addons.sol_assistant.services.read_specs import MASTER_DATA, laboratory_work
from odoo.addons.sol_assistant.services.summaries import selection_label
from odoo.addons.sol_laboratory.constants.catalog import CERTIFICATE_KINDS
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_ACCREDITATION_CERTIFICATE,
    MODEL_ACCREDITATION_SCOPE_LINE,
    MODEL_MACHINE,
    MODEL_MACHINE_METHOD,
    MODEL_MACHINE_SERVICE,
    MODEL_PARAMETER_AUTHORIZATION,
    MODEL_PARAMETER_METHOD,
    MODEL_PERSON,
    MODEL_REGULATION_LIMIT,
    MODEL_TEST_PARAMETER,
    MODEL_TESTING_METHOD,
)

_lt = LazyTranslate(__name__)

# The latest services of a machine a read gives.
SERVICES_SHOWN = 5

# The methods and fields of the models this file calls, which the assistant's self-check finds on the models.
USES = [
    *(
        (MODEL_ACCREDITATION_CERTIFICATE, name)
        for name in ("issuing_body", "valid_from", "valid_until", "document_missing")
    ),
    *(
        (MODEL_ACCREDITATION_SCOPE_LINE, name)
        for name in ("certificate_id", "method_id", "sample_type_ids", "parameter_ids", "to_confirm")
    ),
    *(
        (MODEL_TESTING_METHOD, name)
        for name in (
            "field_id",
            "step_ids.sequence",
            "step_ids.duration_minutes",
            "step_ids.instruction",
            "step_ids.location_id",
        )
    ),
    *(
        (MODEL_PARAMETER_METHOD, name)
        for name in (
            "parameter_id",
            "method_id",
            "department_id",
            "subcontractor_id",
            "turnaround_days",
            "duration_minutes",
            "capacity",
            "applicability_ids.sample_type_id",
            "applicability_ids.unit_id",
            "applicability_ids.lod",
            "applicability_ids.loq",
            "applicability_ids.is_accredited",
            "applicability_ids.is_default",
        )
    ),
    (MODEL_TEST_PARAMETER, "main_group_id"),
    *((MODEL_ACCREDITATION_CERTIFICATE, name) for name in ("code", "name", "kind", "valid_until", "report_mark")),
    (MODEL_ACCREDITATION_SCOPE_LINE, "_covering_certificates"),
    *(
        (MODEL_REGULATION_LIMIT, name)
        for name in (
            "parameter_id",
            "regulation_id",
            "sample_type_id",
            "min_value",
            "min_set",
            "max_value",
            "max_set",
            "limit_text",
            "unit_id",
        )
    ),
    *(
        (MODEL_MACHINE, name)
        for name in (
            "model",
            "location_id",
            "status",
            "_usable_until",
            "next_calibration_date",
            "maintenance_interval_days",
            "next_maintenance_date",
            "service_warning",
        )
    ),
    *((MODEL_MACHINE_METHOD, name) for name in ("machine_id", "method_id", "duration_minutes", "capacity")),
    *(
        (MODEL_MACHINE_SERVICE, name)
        for name in ("machine_id", "kind", "service_date", "next_due_date", "performed_by")
    ),
    *((MODEL_PARAMETER_AUTHORIZATION, name) for name in ("parameter_id", "person_id")),
    (MODEL_PERSON, "department_id"),
]


def reads(model):
    return lambda env: env[model].has_access("read")


def reads_machines(env):
    return laboratory_work(env) and env[MODEL_MACHINE].has_access("read")


def reads_authorizations(env):
    return laboratory_work(env) and env[MODEL_PARAMETER_AUTHORIZATION].has_access("read")


def named(records):
    return [{"id": record.id, "name": record.display_name} for record in records]


def expired(day):
    return bool(day) and day < fields.Date.today()


def schema(argument, description):
    return {
        "type": "object",
        "properties": {argument: {"type": "integer", "description": description}},
        "required": [argument],
        "additionalProperties": False,
    }


def scope_line(line):
    return {
        "id": line.id,
        "method": {"id": line.method_id.id, "code": line.method_id.code, "name": line.method_id.name},
        "sample_types": named(line.sample_type_ids),
        "parameters": named(line.parameter_ids),
        "to_confirm": line.to_confirm,
    }


@assistant_operation(
    "accreditation_certificate.scope",
    "An accreditation certificate by its id, with its validity, whether it has expired or is archived, whether its "
    "document is missing, and every line of its scope: the testing method, its sample types and its parameters.",
    schema("certificate_id", "The certificate's id"),
    TIER_READ,
    category=MASTER_DATA,
    label=_lt("Reading a certificate's scope"),
    done_label=_lt("Read a certificate's scope"),
    available=reads(MODEL_ACCREDITATION_CERTIFICATE),
    records=lambda env, arguments, data: [env[MODEL_ACCREDITATION_CERTIFICATE].browse(data["id"])],
)
def certificate_scope(env, arguments):
    certificate = find_any(env, MODEL_ACCREDITATION_CERTIFICATE, arguments["certificate_id"])
    lines = env[MODEL_ACCREDITATION_SCOPE_LINE].search([("certificate_id", "=", certificate.id)])
    return {
        "id": certificate.id,
        "code": certificate.code,
        "issuing_body": certificate.issuing_body or "",
        "valid_from": certificate.valid_from or False,
        "valid_until": certificate.valid_until or False,
        "expired": expired(certificate.valid_until),
        "archived": not certificate.active,
        "document_missing": certificate.document_missing,
        "scope_lines": [scope_line(line) for line in lines],
    }


def machine_link(link):
    machine = link.machine_id
    return {
        "machine": {"id": machine.id, "code": machine.code, "name": machine.name},
        "duration_minutes": link.duration_minutes,
        "capacity": link.capacity,
        "status": selection_label(machine, "status", machine.status) if machine.status else "",
        "usable_now": machine._usable_until() > fields.Datetime.now(),
        "next_calibration_date": machine.next_calibration_date or False,
    }


def way_row(way):
    return {
        "id": way.id,
        "parameter": {"id": way.parameter_id.id, "name": way.parameter_id.display_name},
        "method": {"id": way.method_id.id, "name": way.method_id.display_name},
        "in_house_department": way.department_id.display_name or "",
        "subcontractor": way.subcontractor_id.display_name or "",
        "turnaround_days": way.turnaround_days,
        "duration_minutes": way.duration_minutes,
        "capacity": way.capacity,
        "archived": not way.active,
    }


@assistant_operation(
    "testing_method.links",
    "A testing method by its id, with its steps, the parameters it measures by their ways of testing, the machines "
    "linked to it with a booking's duration and capacity and whether each is in use and calibrated now, and the "
    "certificates whose scope names it with the lines that do. A person without Laboratory work is not given the "
    "machines.",
    schema("method_id", "The testing method's id"),
    TIER_READ,
    category=MASTER_DATA,
    label=_lt("Reading a testing method's links"),
    done_label=_lt("Read a testing method's links"),
    available=reads(MODEL_TESTING_METHOD),
    records=lambda env, arguments, data: [env[MODEL_TESTING_METHOD].browse(data["id"])],
)
def method_links(env, arguments):
    method = find_any(env, MODEL_TESTING_METHOD, arguments["method_id"])
    ways = env[MODEL_PARAMETER_METHOD].with_context(active_test=False).search([("method_id", "=", method.id)])
    lines = env[MODEL_ACCREDITATION_SCOPE_LINE].search([("method_id", "=", method.id)])
    answer = {
        "id": method.id,
        "code": method.code,
        "name": method.name,
        "field": method.field_id.display_name or "",
        "archived": not method.active,
        "steps": [
            {
                "step": step.sequence,
                "minutes": step.duration_minutes,
                "instruction": step.instruction or "",
                "location": step.location_id.display_name or "",
            }
            for step in method.step_ids
        ],
        "ways_of_testing": [way_row(way) for way in ways],
        "certificates": [
            {
                "id": certificate.id,
                "code": certificate.code,
                "valid_until": certificate.valid_until or False,
                "expired": expired(certificate.valid_until),
                "archived": not certificate.active,
                "lines": [scope_line(line) for line in lines if line.certificate_id == certificate],
            }
            for certificate in lines.certificate_id
        ],
    }
    if reads_machines(env):
        links = env[MODEL_MACHINE_METHOD].search([("method_id", "=", method.id)])
        answer["machines"] = [machine_link(link) for link in links]
    return answer


def certificate_row(certificate):
    return {
        "id": certificate.id,
        "code": certificate.code,
        "name": certificate.name or "",
        "kind": certificate.kind,
        "valid_until": certificate.valid_until or False,
        "expired": expired(certificate.valid_until),
        "report_mark": certificate.report_mark or "",
    }


def covering_records(env, way, sample_type):
    """The accreditations, registrations and designations, of any validity, whose scope lines cover the in-house way on
    the sample type."""
    if way.subcontractor_id:
        return env[MODEL_ACCREDITATION_CERTIFICATE]
    key = (way.method_id.id, way.parameter_id.id, sample_type.id)
    kinds = [kind for kind, _label in CERTIFICATE_KINDS]
    covering = env[MODEL_ACCREDITATION_SCOPE_LINE]._covering_certificates({key}, kinds=kinds, any_day=True)
    return covering.get(key, env[MODEL_ACCREDITATION_CERTIFICATE]).with_env(env)


@assistant_operation(
    "test_parameter.ways",
    "A test parameter by its id, with its ways of testing (in-house by a department or by a subcontractor, turnaround, "
    "duration, capacity, the sample types each applies to with unit, detection limits, accreditation and default), "
    "the people authorized to test it, its limits in regulations and the accreditations, registrations and designations "
    "whose scope covers each way on each sample type. "
    "A person without Laboratory work is not given the people.",
    schema("parameter_id", "The test parameter's id"),
    TIER_READ,
    category=MASTER_DATA,
    label=_lt("Reading a parameter's ways of testing"),
    done_label=_lt("Read a parameter's ways of testing"),
    available=reads(MODEL_TEST_PARAMETER),
    records=lambda env, arguments, data: [env[MODEL_TEST_PARAMETER].browse(data["id"])],
)
def parameter_ways(env, arguments):
    parameter = find_any(env, MODEL_TEST_PARAMETER, arguments["parameter_id"])
    ways = env[MODEL_PARAMETER_METHOD].with_context(active_test=False).search([("parameter_id", "=", parameter.id)])
    limits = env[MODEL_REGULATION_LIMIT].search([("parameter_id", "=", parameter.id)])
    answer = {
        "id": parameter.id,
        "code": parameter.code,
        "name": parameter.name,
        "main_group": parameter.main_group_id.display_name or "",
        "archived": not parameter.active,
        "ways_of_testing": [
            {
                **way_row(way),
                "sample_types": [
                    {
                        "sample_type": {"id": item.sample_type_id.id, "name": item.sample_type_id.display_name},
                        "unit": item.unit_id.display_name or "",
                        "lod": item.lod,
                        "loq": item.loq,
                        "accredited": item.is_accredited,
                        "default": item.is_default,
                        "covered_by": [
                            certificate_row(certificate)
                            for certificate in covering_records(env, way, item.sample_type_id)
                        ],
                    }
                    for item in way.applicability_ids
                ],
            }
            for way in ways
        ],
        "regulation_limits": [
            {
                "regulation": {"id": limit.regulation_id.id, "name": limit.regulation_id.display_name},
                "sample_type": limit.sample_type_id.display_name,
                "minimum": limit.min_value if limit.min_set else None,
                "maximum": limit.max_value if limit.max_set else None,
                "text": limit.limit_text or "",
                "unit": limit.unit_id.display_name or "",
            }
            for limit in limits
        ],
    }
    if reads_authorizations(env):
        authorizations = env[MODEL_PARAMETER_AUTHORIZATION].search([("parameter_id", "=", parameter.id)])
        answer["authorized_people"] = [
            {
                "id": person.id,
                "name": person.display_name,
                "department": person.department_id.display_name or "",
            }
            for person in authorizations.person_id
        ]
    return answer


@assistant_operation(
    "machine.setup",
    "A machine by its id, as master data: its status, location, the testing methods it runs with a booking's duration "
    "and capacity, whether it is in use and calibrated now, its calibration and maintenance dates and warning, and "
    "its latest services.",
    schema("machine_id", "The machine's id"),
    TIER_READ,
    category=MASTER_DATA,
    label=_lt("Reading a machine's setup"),
    done_label=_lt("Read a machine's setup"),
    available=reads_machines,
    records=lambda env, arguments, data: [env[MODEL_MACHINE].browse(data["id"])],
)
def machine_setup(env, arguments):
    machine = find_any(env, MODEL_MACHINE, arguments["machine_id"])
    links = env[MODEL_MACHINE_METHOD].search([("machine_id", "=", machine.id)])
    services = env[MODEL_MACHINE_SERVICE].search([("machine_id", "=", machine.id)], limit=SERVICES_SHOWN)
    return {
        "id": machine.id,
        "code": machine.code,
        "name": machine.name,
        "model": machine.model or "",
        "location": machine.location_id.display_name or "",
        "status": selection_label(machine, "status", machine.status) if machine.status else "",
        "archived": not machine.active,
        "usable_now": machine._usable_until() > fields.Datetime.now(),
        "next_calibration_date": machine.next_calibration_date or False,
        "maintenance_interval_days": machine.maintenance_interval_days,
        "next_maintenance_date": machine.next_maintenance_date or False,
        "service_warning": machine.service_warning or "",
        "methods": [
            {
                "link_id": link.id,
                "method": {"id": link.method_id.id, "code": link.method_id.code, "name": link.method_id.name},
                "duration_minutes": link.duration_minutes,
                "capacity": link.capacity,
            }
            for link in links
        ],
        "latest_services": [
            {
                "id": service.id,
                "kind": selection_label(service, "kind", service.kind),
                "date": service.service_date or False,
                "planned": not service.service_date,
                "next_due": service.next_due_date or False,
                "performed_by": service.performed_by or "",
            }
            for service in services
        ],
    }


@assistant_operation(
    "person.authorizations",
    "The test parameters a person, by their id, is authorized to test, with their department; only to someone who "
    "may read the authorizations.",
    schema("person_id", "The person's id"),
    TIER_READ,
    category=MASTER_DATA,
    label=_lt("Reading a person's authorizations"),
    done_label=_lt("Read a person's authorizations"),
    available=reads_authorizations,
    records=lambda env, arguments, data: [env[MODEL_PERSON].browse(data["id"])],
)
def person_authorizations(env, arguments):
    person = find_any(env, MODEL_PERSON, arguments["person_id"])
    authorizations = env[MODEL_PARAMETER_AUTHORIZATION].search([("person_id", "=", person.id)])
    return {
        "id": person.id,
        "name": person.display_name,
        "department": person.department_id.display_name or "",
        "parameters": [
            {"authorization_id": item.id, "id": item.parameter_id.id, "name": item.parameter_id.display_name}
            for item in authorizations
        ],
    }
