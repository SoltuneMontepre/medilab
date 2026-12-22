from datetime import timedelta

from odoo import fields
from odoo.fields import Command
from odoo.tools import SQL

from .schedule_race_case import ScheduleRaceCase
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_DEPARTMENT,
    MODEL_EMPLOYEE,
    MODEL_MACHINE,
    MODEL_MACHINE_BOOKING,
    MODEL_MACHINE_METHOD,
    MODEL_MACHINE_SERVICE,
    MODEL_PARAMETER_METHOD,
    MODEL_PARAMETER_METHOD_SAMPLE_TYPE,
    MODEL_PERSON,
    MODEL_RES_PARTNER,
    MODEL_RES_USERS,
    MODEL_RESOURCE,
    MODEL_SAMPLE,
    MODEL_SAMPLE_HANDOVER,
    MODEL_SAMPLE_TEST,
    MODEL_TASK,
    MODEL_TEST_REQUEST,
    MODEL_TESTING_FIELD,
    MODEL_TESTING_METHOD,
)
from odoo.addons.sol_laboratory.constants.xml_ids import ADMINISTRATOR_PERSON
from odoo.addons.sol_laboratory.services.record_id import persisted_id, persisted_ids

PASSWORD = "scheduling-transaction-test"
SECOND_HEAD_PERMISSIONS = (
    "sample_test_read_all",
    "machine_booking_read_own_department",
    "machine_booking_edit_own_department",
    "plan_revision_read_all",
    "plan_revision_move_read_all",
)


class CrossDepartmentRaceCase(ScheduleRaceCase):
    """The fixture's first person also tests for a second department, as the Lab Head does across departments: its own
    machine runs the fixture's parameter by another method without a room, and the head of the second department, the
    fixture's third person, approves its bookings. The first person holds the first test's task and the second
    department's test's task."""

    def prepare(self, env):
        super().prepare(env)

        def create(model, values):
            return self.create_owned(env, model, values)

        department = create(MODEL_DEPARTMENT, {"name": f"Second scheduling {self.token}"})
        self.second_department_id = department.id
        user = create(
            MODEL_RES_USERS,
            {
                "name": f"Second head {self.token}",
                "login": f"scheduling.{self.token}.3",
                "password": PASSWORD,
                "group_ids": [Command.set(persisted_ids(env.ref("base.group_user")))],
            },
        )
        head = create(
            MODEL_PERSON,
            {
                "name": f"Second head {self.token}",
                "department_id": department.id,
                "user_id": user.id,
                "tz": "UTC",
                "permission_ids": [
                    Command.set(
                        [persisted_id(env.ref(f"sol_laboratory.permission_{code}")) for code in SECOND_HEAD_PERMISSIONS]
                    )
                ],
            },
        )
        self.person_ids.append(head.id)
        self.user_ids.append(user.id)
        self.partner_ids.append(user.partner_id.id)
        self.owned.setdefault(MODEL_EMPLOYEE, []).extend(head.employee_id.ids)
        self.owned.setdefault(MODEL_RESOURCE, []).extend(head.employee_id.resource_id.ids)
        self.owned.setdefault(MODEL_RES_PARTNER, []).extend((user.partner_id | head.work_contact_id).ids)

        first_test = env[MODEL_SAMPLE_TEST].browse(self.test_ids[0])
        parameter = first_test.parameter_id
        sample_type = first_test.sample_id.sample_type_id
        field = env[MODEL_TESTING_FIELD].search([("code", "=", self.token)])
        unit = (
            env[MODEL_PARAMETER_METHOD_SAMPLE_TYPE]
            .search([("parameter_id", "=", parameter.id), ("sample_type_id", "=", sample_type.id)], limit=1)
            .unit_id
        )
        method = create(
            MODEL_TESTING_METHOD,
            {"code": f"{self.token}-2", "name": "Second scheduling method", "field_id": field.id},
        )
        way = create(
            MODEL_PARAMETER_METHOD,
            {"parameter_id": parameter.id, "method_id": method.id, "department_id": department.id},
        )
        create(
            MODEL_PARAMETER_METHOD_SAMPLE_TYPE,
            {
                "parameter_id": parameter.id,
                "parameter_method_id": way.id,
                "sample_type_id": sample_type.id,
                "unit_id": unit.id,
            },
        )
        machine = create(MODEL_MACHINE, {"code": f"{self.token}-2", "name": f"Second machine {self.token}"})
        self.second_machine_id = machine.id
        create(
            MODEL_MACHINE_SERVICE,
            {
                "machine_id": machine.id,
                "kind": "calibration",
                "service_date": "2020-01-01",
                "next_due_date": "2099-12-31",
            },
        )
        create(MODEL_MACHINE_METHOD, {"method_id": method.id, "machine_id": machine.id, "duration_minutes": 40})
        request = create(
            MODEL_TEST_REQUEST,
            {
                "customer_id": first_test.sample_id.request_id.customer_id.id,
                "committed_date": fields.Date.today() + timedelta(days=60),
                "sample_ids": [
                    Command.create(
                        {
                            "customer_sample_name": f"Second scheduling sample {self.token}",
                            "sample_type_id": sample_type.id,
                            "physical_state": "liquid",
                            "test_ids": [
                                Command.create(
                                    {
                                        "parameter_id": parameter.id,
                                        "parameter_method_id": way.id,
                                        "accepted_method_id": way.id,
                                    }
                                )
                            ],
                        }
                    )
                ],
            },
        )
        self.owned.setdefault(MODEL_SAMPLE, []).extend(request.sample_ids.ids)
        test = request.sample_ids.test_ids
        self.owned.setdefault(MODEL_SAMPLE_TEST, []).extend(test.ids)
        self.test_ids.append(test.id)
        administrator = env.ref(ADMINISTRATOR_PERSON).user_id
        request.with_user(administrator).action_confirm()
        request.sample_ids.with_user(administrator).action_receive(
            1, self.env.ref("sol_laboratory.packaging_type_bottle"), "good"
        )
        # Staff hand the sample over to the department that tests it, which has received it.
        request.sample_ids._mark_labels_printed()
        env[MODEL_SAMPLE_HANDOVER].create(
            [
                {
                    "sample_id": sample.id,
                    "department_id": department.id,
                    "received_at": fields.Datetime.now(),
                    "received_by_id": head.id,
                }
                for sample in request.sample_ids
                for department in sample._test_departments()
            ]
        )
        task = env[MODEL_TASK].search([("document_model", "=", MODEL_SAMPLE_TEST), ("document_id", "=", test.id)])
        self.assertEqual((len(task), task.department_id), (1, department))
        self.task_ids.append(task.id)
        self.owned.setdefault(MODEL_TASK, []).extend(task.ids)
        # The first person holds the first test's task and the second department's, which only a person who may claim
        # the testing tasks of every department may hold.
        tester = self.person_ids[0]
        self.grant(env, 0, ("task_edit_all",))
        env[MODEL_TASK].browse([self.task_ids[0], task.id]).write({"assignee_id": tester, "status": "assigned"})

    def booking_of(self, env, number):
        """The open booking of the fixture's test of the number."""
        return env[MODEL_MACHINE_BOOKING].search(
            [("sample_test_id", "=", self.test_ids[number]), ("status", "!=", "cancelled")]
        )

    def approve(self, number, approver):
        """The fixture's person of the approver approves the booking of the fixture's test of the number."""

        def action(env):
            self.booking_of(env, number).with_user(self.user_ids[approver]).action_approve()

        return action

    def tester_overlaps(self, env):
        """The pairs of reserved bookings of the first person whose intervals overlap, outside one shared interval."""
        env.cr.execute(
            SQL(
                "SELECT a.id, b.id FROM medilab_machine_booking a JOIN medilab_machine_booking b"
                " ON a.person_id = b.person_id AND a.id < b.id"
                " AND tsrange(a.starts_at, a.ends_at) && tsrange(b.starts_at, b.ends_at)"
                " AND NOT (a.machine_id = b.machine_id AND a.starts_at = b.starts_at AND a.ends_at = b.ends_at)"
                " WHERE a.person_id = %s AND a.status IN ('scheduled', 'in_progress')"
                " AND b.status IN ('scheduled', 'in_progress')",
                self.person_ids[0],
            )
        )
        return env.cr.fetchall()
