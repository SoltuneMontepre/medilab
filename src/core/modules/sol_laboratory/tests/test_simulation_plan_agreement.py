import random
from datetime import date, timedelta

from freezegun import freeze_time

from odoo.fields import Command
from odoo.tests import tagged

from .location_case import LocationCase
from .schedule_invariants_case import ScheduleInvariantsCase
from .scheduling_case import MONDAY, calibrated
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_MACHINE,
    MODEL_MACHINE_METHOD,
    MODEL_PARAMETER_AUTHORIZATION,
    MODEL_PARAMETER_METHOD,
    MODEL_TEST_REQUEST,
    MODEL_TESTING_METHOD,
    MODEL_TESTING_METHOD_STEP,
)

COMMITTED = date(2026, 10, 20)
# Each seed is one scenario; a scenario the simulation and the plan place differently fails the suite.
SEEDS = range(16)


# A load at the start of the working day must not start at the frozen time, or nothing could join it.
@freeze_time(MONDAY - timedelta(minutes=5))
@tagged("post_install", "-at_install")
class TestSimulationPlanAgreement(ScheduleInvariantsCase, LocationCase):
    """The order's simulation, before the samples arrive, and the department's plan, once they have, place the same
    tests in the same slots: same data, time, priority and constraints. Lead runs on the fast and the slow machine;
    cadmium and arsenic share the metals method of ICP-MS 1, which digests each load in the meeting room first."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env.company.tz = "UTC"
        cls.metals = cls.env[MODEL_TESTING_METHOD].create(
            {"code": "SMEWW 3125B", "name": "Metals by ICP-MS", "field_id": cls.testing_field.id}
        )
        cls.icp_ms = cls.env[MODEL_MACHINE].create(calibrated({"code": "ICPMS-1", "name": "ICP-MS 1"}))
        cls.load = cls.env[MODEL_MACHINE_METHOD].create(
            {"machine_id": cls.icp_ms.id, "method_id": cls.metals.id, "duration_minutes": 120, "capacity": 3}
        )
        cls.env[MODEL_TESTING_METHOD_STEP].create(
            {
                "method_id": cls.metals.id,
                "sequence": 1,
                "duration_minutes": 30,
                "instruction": "Digest",
                "location_id": cls.room.id,
            }
        )
        cls.ways = [cls.pair]
        for name in ("Cadmium (Cd)", "Arsenic (As)"):
            parameter = cls.create_parameter(name, cls.group)
            way = cls.env[MODEL_PARAMETER_METHOD].create(
                {"parameter_id": parameter.id, "method_id": cls.metals.id, "department_id": cls.department.id}
            )
            cls.offer(parameter, cls.sample_type, way)
            cls.ways.append(way)
        cls.people = cls.tester | cls.other_tester

    def authorize_only(self, people):
        authorizations = self.env[MODEL_PARAMETER_AUTHORIZATION]
        parameters = self.env["medilab.test.parameter"].concat(*(way.parameter_id for way in self.ways))
        authorizations.search([("parameter_id", "in", parameters.ids)]).unlink()
        authorizations.create(
            [{"person_id": person.id, "parameter_id": parameter.id} for person in people for parameter in parameters]
        )

    def scenario(self, seed):
        """The samples of an order, each with the ways of its tests, and who may test them."""
        chance = random.Random(seed)
        people = self.people if chance.random() < 0.5 else self.tester
        self.load.capacity = chance.choice((1, 2, 3))
        samples = [
            [way for way in self.ways if chance.random() < 0.6] or [chance.choice(self.ways)]
            for _sample in range(chance.randint(1, 3))
        ]
        return people, samples

    def order_arrives(self, samples):
        """The order's test request, confirmed, whose samples the department receives at once; its testing tasks wait
        in the department's queue."""
        request = self.env[MODEL_TEST_REQUEST].create(
            {
                "customer_id": self.customer.id,
                "committed_date": COMMITTED,
                "sample_ids": [
                    Command.create(
                        {
                            "customer_sample_name": f"Sample {number}",
                            "sample_type_id": self.sample_type.id,
                            "physical_state": "liquid",
                            "test_ids": [
                                Command.create(
                                    {
                                        "parameter_id": way.parameter_id.id,
                                        "parameter_method_id": way.id,
                                        "accepted_method_id": way.id,
                                    }
                                )
                                for way in ways
                            ],
                        }
                    )
                    for number, ways in enumerate(samples)
                ],
            }
        )
        tests = request.sample_ids.test_ids.sorted("id")
        for test in tests:
            self.testing_task(test)
        return tests

    def test_the_simulation_places_each_test_where_the_plan_does(self):
        for seed in SEEDS:
            with self.subTest(seed=seed), self.rolled_back():
                people, samples = self.scenario(seed)
                self.authorize_only(people)
                items = [(number, way) for number, ways in enumerate(samples) for way in ways]

                simulated = self.env[MODEL_TEST_REQUEST]._simulate_items(items, MONDAY, answer_date=COMMITTED)
                tests = self.order_arrives(samples)

                planned = [
                    (
                        booking.machine_id,
                        booking.sudo().held_person_id,
                        booking.starts_at,
                        booking.ends_at,
                    )
                    for booking in (
                        test.booking_ids.filtered(lambda booking: booking.status == "proposed") for test in tests
                    )
                ]
                self.assertEqual(simulated["slots"], planned, (seed, people.mapped("name"), samples))
                self.assert_schedule_invariants(tests)

    def test_a_shared_load_takes_one_place_for_the_parameters_of_one_sample(self):
        self.authorize_only(self.tester)
        self.load.capacity = 2
        cadmium, arsenic = self.ways[1:]
        items = [(number, way) for number in range(3) for way in (cadmium, arsenic)]

        simulated = self.env[MODEL_TEST_REQUEST]._simulate_items(items, MONDAY, answer_date=COMMITTED)

        starts = [slot[2] for slot in simulated["slots"]]
        load = timedelta(minutes=120)
        self.assertEqual(starts, [MONDAY] * 4 + [MONDAY + load] * 2)
        self.assertEqual(simulated["finish"], MONDAY + 2 * load)
        self.assertFalse(simulated["missing"])

    def test_an_expected_test_due_soon_is_held_before_an_order_due_soon_of_its_date(self):
        # Promised for Tuesday, both are due at the end of Monday, within the urgency threshold: the plan places them as
        # due soon, the expected test first since its request was confirmed before the order arrives.
        tuesday = MONDAY.date() + timedelta(days=1)
        self.authorize_only(self.tester)
        self.load.capacity = 1
        cadmium = self.ways[1]
        request = self.env[MODEL_TEST_REQUEST].create(
            {
                "customer_id": self.customer.id,
                "committed_date": tuesday,
                "sample_ids": [
                    Command.create(
                        {
                            "customer_sample_name": "Expected sample",
                            "sample_type_id": self.sample_type.id,
                            "physical_state": "liquid",
                            "test_ids": [Command.create({"parameter_id": cadmium.parameter_id.id})],
                        }
                    )
                ],
            }
        )
        request.action_confirm()
        self.assertEqual(request.sample_ids.test_ids.priority, "due_soon", "Precondition")

        simulated = self.env[MODEL_TEST_REQUEST]._simulate_items([(0, cadmium)], MONDAY, answer_date=tuesday)

        self.assertEqual(simulated["slots"][0][2], MONDAY + timedelta(minutes=120))

    def test_an_order_joins_a_later_run_in_the_simulation_as_in_the_plan(self):
        # ICP-MS 1 is free from now, and a run of the metals method is scheduled at noon with a place left.
        self.authorize_only(self.tester)
        self.load.capacity = 3
        cadmium = self.ways[1]
        noon = MONDAY + timedelta(hours=4)
        run = self.order_arrives([[cadmium]]).booking_ids.filtered(lambda booking: booking.status == "proposed")
        run._set({"status": "scheduled", "starts_at": noon, "ends_at": noon + timedelta(minutes=120)})

        simulated = self.env[MODEL_TEST_REQUEST]._simulate_items([(0, cadmium)], MONDAY, answer_date=COMMITTED)
        tests = self.order_arrives([[cadmium]])

        proposal = tests.booking_ids.filtered(lambda booking: booking.status == "proposed")
        self.assertEqual(simulated["slots"][0][2], noon)
        self.assertEqual(
            simulated["slots"],
            [(proposal.machine_id, proposal.sudo().held_person_id, proposal.starts_at, proposal.ends_at)],
        )
