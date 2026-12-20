from datetime import timedelta

from odoo import fields
from odoo.fields import Command

from .demo_orders import seed_request_orders
from .demo_results import _enter, _scan, hand_over
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_IR_MODEL_DATA,
    MODEL_PARAMETER_METHOD,
    MODEL_PERSON,
    MODEL_RES_USERS,
    MODEL_SAMPLE_TEST,
    MODEL_TASK,
    MODEL_TEST_REQUEST,
)
from odoo.addons.sol_laboratory.services.model_lookup import reference_as

SHOWCASE_REQUEST = "sol_demo.demo_test_request_outsourcing_showcase"
DRAFT_RESULT = "sol_demo.demo_test_result_outsourcing_draft"
# The samples of the request, in order: the end of their xml id and of their test's, the customer's name for them, the
# end of the xml ids of their sample type and regulation, the in-house way the customer accepted, and the person whose
# testing task it is with the head who assigned it. The last sample is handed over to Chemistry and not scanned there
# yet, so its test has no testing task.
DOMESTIC = ("domestic_water", "qcvn_01_1_2024")
BOTTLED = ("bottled_water", "qcvn_6_1")
SAMPLES = (
    ("lead_assigned", "Nước máy sau bể chứa, điểm lấy BC-91", DOMESTIC, "lead_aas", ("tester", "head_of_chemistry")),
    (
        "lead_with_result",
        "Nước máy sau bể chứa, điểm lấy BC-92",
        DOMESTIC,
        "lead_aas",
        ("tester", "head_of_chemistry"),
    ),
    (
        "coliforms",
        "Nước tinh khiết Aquafina 500 mL, lô 2703",
        BOTTLED,
        "coliforms_membrane",
        ("microbiology_tester", "head_of_microbiology"),
    ),
    ("cadmium_delivering", "Nước tinh khiết Aquafina 500 mL, lô 2704", BOTTLED, "cadmium_icpoes", None),
)
# The draft lead result of the second sample, in mg/L.
DRAFT_VALUE = 0.004


def seed_outsourcing_showcase(env):
    """A test request of Công ty TNHH Nước Uống Sạch whose Tests tab shows each rule of Send to Subcontractor: a lead test
    assigned in Chemistry, which the head of Chemistry and the Lab Head send; a lead test with a draft result, which
    nobody sends; a coliforms test assigned in Microbiology, which the head of Microbiology and the Lab Head send; and a
    cadmium test whose sample is on its way to Chemistry, which the head of Chemistry, the department of its accepted
    way, and the Lab Head send before Chemistry received it. Each test was accepted on the in-house way of its order,
    which Phương Bắc also tests by, and none is suggested for outsourcing."""
    if env.ref(SHOWCASE_REQUEST, raise_if_not_found=False):
        return
    ways = env[MODEL_PARAMETER_METHOD]
    request = env[MODEL_TEST_REQUEST].create(
        {
            "customer_id": env.ref("sol_demo.demo_customer_nuoc_sach").id,
            "committed_date": fields.Date.today() + timedelta(days=5),
            "sample_ids": [
                Command.create(
                    {
                        "customer_sample_name": name,
                        "sample_type_id": env.ref(f"sol_demo.demo_sample_type_{sample_type}").id,
                        "physical_state": "liquid",
                        "regulation_id": env.ref(f"sol_demo.demo_regulation_{regulation}").id,
                        "test_ids": [
                            Command.create(_accepted(reference_as(ways, f"sol_demo.demo_parameter_method_{way}")))
                        ],
                    }
                )
                for _key, name, (sample_type, regulation), way, _people in SAMPLES
            ],
        }
    )
    # A request from a paid order is confirmed with the order already.
    if request.status == "draft":
        request.action_confirm()
    samples = request.sample_ids.sorted("id")
    samples.with_user(env.ref("sol_demo.demo_res_users_sample_delivery_staff")).action_receive(
        2, env.ref("sol_laboratory.packaging_type_bottle"), "good"
    )
    hand_over(env, samples)
    _scan(env, samples[:-1])
    for (_key, _name, _kind, _way, people), sample in zip(SAMPLES, samples, strict=True):
        if people:
            _assign(env, sample.test_ids, *people)
    tester = reference_as(env[MODEL_RES_USERS], "sol_demo.demo_res_users_tester")
    result = _enter(env, tester, samples[1].test_ids, value=DRAFT_VALUE, conclusion="pass")
    # The department's plan suggests outsourcing a test it cannot finish in time; these show the rules without one.
    samples.test_ids.outsourcing_suggested = False
    seed_request_orders(env, request)

    records = [("demo_test_request_outsourcing_showcase", request), ("demo_test_result_outsourcing_draft", result)]
    for (key, _name, _kind, _way, _people), sample in zip(SAMPLES, samples, strict=True):
        records += [
            (f"demo_sample_outsourcing_{key}", sample),
            (f"demo_sample_test_outsourcing_{key}", sample.test_ids),
        ]
    env[MODEL_IR_MODEL_DATA]._update_xmlids(
        [{"xml_id": f"sol_demo.{xml_id}", "record": record, "noupdate": True} for xml_id, record in records]
    )


def _accepted(way):
    """A test of the way's parameter that the customer accepted on the way."""
    return {"parameter_id": way.parameter_id.id, "parameter_method_id": way.id, "accepted_method_id": way.id}


def _assign(env, test, person, head):
    """The head of the department assigns the test's testing task to the person, both given by the end of their xml id."""
    people = env[MODEL_PERSON]
    env[MODEL_TASK].search([("document_model", "=", MODEL_SAMPLE_TEST), ("document_id", "=", test.id)]).write(
        {
            "assignee_id": reference_as(people, f"sol_demo.demo_person_{person}").id,
            "assigned_by_id": reference_as(people, f"sol_demo.demo_person_{head}").id,
            "status": "assigned",
        }
    )
