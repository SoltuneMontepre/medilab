from odoo.fields import Command
from odoo.tests import TransactionCase

from odoo.addons.sol_laboratory.constants.models import MODEL_DEPARTMENT, MODEL_PERMISSION, MODEL_PERSON
from odoo.addons.sol_laboratory.services.model_lookup import reference_as
from odoo.addons.sol_laboratory.services.record_id import persisted_id, persisted_ids
from odoo.addons.sol_laboratory.tests.signing_ready import make_ready


class PeopleCase(TransactionCase):
    """Chemistry and Microbiology, with a person in each who signs in."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.chemistry, cls.microbiology = cls.env[MODEL_DEPARTMENT].create(
            [{"name": "Chemistry"}, {"name": "Microbiology"}]
        )
        cls.chemist = cls.create_person("Nguyen Van An", cls.chemistry, "an.nguyen")
        cls.microbiologist = cls.create_person("Tran Thi Binh", cls.microbiology, "binh.tran")

    @classmethod
    def create_person(cls, name, department=None, login=None, permissions=(), roles=None, ready=True):
        vals = {"name": name, "department_id": department.id if department else False}
        if login:
            vals["login"] = login
        if permissions:
            vals["permission_ids"] = [Command.set(persisted_ids(cls.permissions(*permissions)))]
        if roles:
            vals["role_ids"] = [Command.set(persisted_ids(roles))]
        person = cls.env[MODEL_PERSON].create(vals)
        # A person who signs in can sign, as the people of the laboratory have set up their signature.
        return make_ready(person) if login and ready else person

    @classmethod
    def create_team(cls, name, department):
        return cls.env[MODEL_DEPARTMENT].create({"name": name, "parent_id": department.id})

    @classmethod
    def permissions(cls, *codes):
        return cls.env[MODEL_PERMISSION].concat(
            reference_as(cls.env[MODEL_PERMISSION], f"sol_laboratory.permission_{code.replace('.', '_')}")
            for code in codes
        )

    @classmethod
    def grant(cls, person, *codes):
        person.permission_ids = [Command.link(persisted_id(permission)) for permission in cls.permissions(*codes)]

    @staticmethod
    def as_person(records, person):
        return records.with_user(person.user_id)
