from odoo.fields import Command
from odoo.tests import TransactionCase
from odoo.tools import SQL

from odoo.addons.sol_laboratory.constants.models import (
    MODEL_DEPARTMENT,
    MODEL_MACHINE_METHOD,
    MODEL_MEASUREMENT_UNIT,
    MODEL_PARAMETER_AUTHORIZATION,
    MODEL_PARAMETER_GROUP,
    MODEL_PARAMETER_METHOD,
    MODEL_PARAMETER_METHOD_SAMPLE_TYPE,
    MODEL_PERSON,
    MODEL_SAMPLING_REQUIREMENT,
    MODEL_TEST_PARAMETER,
    MODEL_TESTING_FIELD,
    MODEL_TESTING_METHOD,
    MODEL_UNIT_CATEGORY,
)
from odoo.addons.sol_laboratory.services.record_id import persisted_id, persisted_ids

# Working days results of the case's ways of testing take from sample receipt.
STANDARD_TURNAROUND = 5
# Minutes a test of an in-house way the case offers takes when no machine runs its method.
WAY_DURATION = 60
# Unit of the sampling requirements the case states, apart from the unit its ways of testing report in.
SAMPLING_UNIT = "Bottle (sampling)"


class MasterDataCase(TransactionCase):
    """A unit, a method, a group and a parameter tested by one way of testing, offered on no sample type yet."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.category = cls.env[MODEL_UNIT_CATEGORY].create({"name": "Mass per mass"})
        cls.unit = cls.env[MODEL_MEASUREMENT_UNIT].create({"name": "mg/g", "category_id": cls.category.id})
        cls.testing_field = cls.env[MODEL_TESTING_FIELD].create({"code": "HHT", "name": "Chemistry"})
        cls.method = cls.env[MODEL_TESTING_METHOD].create(
            {"code": "TCVN 8126:2009", "name": "Lead by AAS", "field_id": cls.testing_field.id}
        )
        cls.group = cls.env[MODEL_PARAMETER_GROUP].create({"name": "Heavy metals"})
        cls.parameter = cls.create_parameter("Lead (Pb)", cls.group)
        cls.department = cls.env[MODEL_DEPARTMENT].create({"name": "Analytical chemistry"})
        cls.pair = cls.env[MODEL_PARAMETER_METHOD].create(
            {
                "parameter_id": cls.parameter.id,
                "method_id": cls.method.id,
                "department_id": cls.department.id,
                "turnaround_days": STANDARD_TURNAROUND,
            }
        )

    @classmethod
    def offer(cls, parameter, sample_type, way=None, **vals):
        """Make a way of testing of the parameter apply to the sample type in the case's unit: the given way, or else the
        parameter's first, created in the case's department when it has none. The first way offered on a sample type
        becomes its default. A way without a standard turnaround gets the case's, an in-house way is set up so its tests
        can be scheduled, and a method stating no sample to collect for the sample type states one bottle."""
        if not way:
            way = parameter.method_ids[:1] or cls.env[MODEL_PARAMETER_METHOD].create(
                {"parameter_id": parameter.id, "method_id": cls.method.id, "department_id": cls.department.id}
            )
        if not way.turnaround_days:
            way.turnaround_days = STANDARD_TURNAROUND
        cls._set_up_way(way)
        cls.require_sampling(way.method_id, sample_type)
        return cls.env[MODEL_PARAMETER_METHOD_SAMPLE_TYPE].create(
            {
                "parameter_method_id": way.id,
                "sample_type_id": sample_type.id,
                "unit_id": cls.unit.id,
                "is_default": not parameter._default_way(sample_type),
                **vals,
            }
        )

    @classmethod
    def _set_up_way(cls, way):
        """Give an in-house way what its tests need to be scheduled, unless it has it: the case's duration when no
        machine runs its method, and a person of its department authorized for its parameter."""
        if way.subcontractor_id:
            return
        if not way.duration_minutes and not cls.env[MODEL_MACHINE_METHOD].search_count(
            [("method_id", "=", way.method_id.id)]
        ):
            way.duration_minutes = WAY_DURATION
        authorizations = cls.env[MODEL_PARAMETER_AUTHORIZATION]
        authorized = authorizations.search([("parameter_id", "=", way.parameter_id.id)]).person_id
        if authorized.filtered(lambda person: person.department_id == way.department_id):
            return
        people = cls.env[MODEL_PERSON]
        analyst = people.search([("department_id", "=", way.department_id.id)], limit=1) or people.create(
            {"name": f"Analyst of {way.department_id.name}", "department_id": way.department_id.id}
        )
        authorizations.create({"person_id": analyst.id, "parameter_id": way.parameter_id.id})

    @classmethod
    def require_sampling(cls, method, sample_type, **vals):
        """The sampling requirement of the method on the sample type, created with vals when it has none, or changed
        to them."""
        requirements = cls.env[MODEL_SAMPLING_REQUIREMENT]
        requirement = requirements.search([("method_id", "=", method.id), ("sample_type_id", "=", sample_type.id)])
        if requirement:
            if vals:
                requirement.write(vals)
            return requirement
        units = cls.env[MODEL_MEASUREMENT_UNIT]
        unit = units.search([("name", "=", SAMPLING_UNIT), ("category_id", "=", cls.category.id)], limit=1)
        return requirements.create(
            {
                "method_id": method.id,
                "sample_type_id": sample_type.id,
                "amount": 1,
                "unit_id": (unit or units.create({"name": SAMPLING_UNIT, "category_id": cls.category.id})).id,
                "container_type": "Bottle",
                "preservation": "None",
                **vals,
            }
        )

    @staticmethod
    def archive_in_use(record):
        """Archive the record although others still use it, as an import or a database fix can leave it."""
        record.env.cr.execute(
            SQL("UPDATE %s SET active = FALSE WHERE id = ANY(%s)", SQL.identifier(record._table), record.ids)
        )
        record.invalidate_recordset(["active"])

    @staticmethod
    def scope_line(method, parameters, sample_types):
        """A command that adds a certificate scope line of the method on the parameters and sample types."""
        return Command.create(
            {
                "method_id": persisted_id(method),
                "parameter_ids": [Command.set(persisted_ids(parameters))],
                "sample_type_ids": [Command.set(persisted_ids(sample_types))],
            }
        )

    @classmethod
    def create_parameter(cls, name, group, **vals):
        return cls.env[MODEL_TEST_PARAMETER].create(
            {"name": name, "group_ids": [group.id], "main_group_id": group.id, **vals}
        )


class UnshippedPermissionCase(TransactionCase):
    """Test parameters that also list read, delete and sign, whose permissions no module ships, so tests create them."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.classPatch(
            type(cls.env[MODEL_TEST_PARAMETER]),
            "_permission_actions",
            ("read", "create", "edit", "archive", "delete", "sign"),
        )
