from datetime import timedelta

from odoo import fields
from odoo.fields import Command

from .demo_handover_signatures import sign_split_samples
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_IR_MODEL_DATA,
    MODEL_PERSON,
    MODEL_SAMPLE_HANDOVER,
    MODEL_SAMPLE_TEST,
    MODEL_TASK,
    MODEL_TEST_REQUEST,
    MODEL_TEST_RESULT,
)

TESTER = "sol_demo.demo_res_users_tester"
LAB_HEAD = "sol_demo.demo_res_users_lab_head"
LEAD = "sol_demo.demo_test_parameter_lead"

SAMPLE_NAMES = (
    "Nước máy sau bể chứa, điểm lấy BC-21",
    "Nước sau hệ thống lọc RO, điểm lấy RO-22",
    "Nước máy vòi bếp, điểm lấy NB-23",
    "Nước máy khu văn phòng, điểm lấy VP-24",
)


def seed_results(env):
    """Results through their approval: a completed sample, a failed result awaiting approval beside a cancelled test,
    a rejected result followed by a text retest under the testing task its rejection opened, and a result the head of
    department entered and sent, awaiting their own approval."""
    if env.ref("sol_demo.demo_test_request_results", raise_if_not_found=False):
        return
    tester = env.ref(TESTER)
    head = env.ref("sol_demo.demo_res_users_head_of_chemistry")
    lead = env.ref(LEAD)
    ph = env.ref("sol_demo.demo_test_parameter_ph")
    request = _received_request(
        env,
        env.ref("sol_demo.demo_customer_an_phu"),
        zip(SAMPLE_NAMES, ((lead, ph), (lead, ph), (lead,), (lead,)), strict=True),
        committed_date=fields.Date.today() + timedelta(days=7),
    )
    completed, waiting, retested, by_head = request.sample_ids.sorted("id")

    for test, value in ((_test(completed, lead), 0.008), (_test(completed, ph), 7.2)):
        result = _enter(env, tester, test, value=value, conclusion="pass")
        result.with_user(tester).action_sign()
        result.with_user(head).action_sign()
    _enter(env, tester, _test(waiting, lead), value=0.015, conclusion="fail").with_user(tester).action_sign()
    _test(waiting, ph).with_user(head).action_cancel("Too little sample was left for pH after the lead digestion.")
    rejected = _enter(env, tester, _test(retested, lead), value=0.12, conclusion="fail")
    rejected.with_user(tester).action_sign()
    rejected.with_user(head).action_reject(
        "The calibration check standard read 15% high; recalibrate the AAS and measure again."
    )
    retest = _enter(env, tester, _test(retested, lead), value_text="Not detected", conclusion="pass")
    retest.with_context(lang="vi_VN").value_text = "Không phát hiện"
    waiting_result = _test(waiting, lead).result_ids
    head_result = _enter(env, head, _test(by_head, lead), value=0.006, conclusion="pass")
    head_result.with_user(head).action_sign()

    env[MODEL_IR_MODEL_DATA]._update_xmlids(
        [
            {"xml_id": "sol_demo.demo_test_request_results", "record": request, "noupdate": True},
            {"xml_id": "sol_demo.demo_test_result_rejected", "record": rejected, "noupdate": True},
            {"xml_id": "sol_demo.demo_test_result_retest", "record": retest, "noupdate": True},
            {"xml_id": "sol_demo.demo_test_result_awaiting_head", "record": waiting_result, "noupdate": True},
            {"xml_id": "sol_demo.demo_test_result_by_head", "record": head_result, "noupdate": True},
        ]
    )


def seed_assessments(env):
    """Results assessed against a requested regulation: a lead value of domestic water below the LOQ whose suggested
    text the tester entered as its text, keeping the measured value, and an arsenic result on cabbage, on which
    QCVN 8-2:2011/BYT sets no limit, sent as insufficient basis. Each is seeded once."""
    tester = env.ref(TESTER)
    customer = env.ref("sol_demo.demo_customer_green_farm")
    if not env.ref("sol_demo.demo_test_result_below_loq", raise_if_not_found=False):
        lead = env.ref(LEAD)
        water = _received_request(env, customer, [("Nước máy sau bể chứa, điểm lấy BC-03", (lead,))])
        below_loq = _enter(env, tester, _test(water.sample_ids, lead), value=0.0005)
        below_loq.with_user(tester).value_text = below_loq.value_suggestion
        langs = [code for code, _name in env["res.lang"].get_installed()]
        below_loq.update_field_translations(
            "value_text",
            {lang: below_loq._below_threshold_text(below_loq.with_context(lang=lang).env) for lang in langs},
        )
        below_loq.with_user(tester).conclusion = "pass"
        env[MODEL_IR_MODEL_DATA]._update_xmlids(
            [{"xml_id": "sol_demo.demo_test_result_below_loq", "record": below_loq, "noupdate": True}]
        )
    if env.ref("sol_demo.demo_test_result_insufficient_basis", raise_if_not_found=False):
        return
    arsenic = env.ref("sol_demo.demo_test_parameter_arsenic")
    cabbage = _received_request(
        env,
        customer,
        [("Bắp cải VinEco 1 kg, lô 1104", (arsenic,))],
        sample_type="sol_demo.demo_sample_type_cabbage",
        physical_state="solid",
        regulation="sol_demo.demo_regulation_qcvn_8_2",
    )
    no_limit = _enter(env, tester, _test(cabbage.sample_ids, arsenic), value=0.25, conclusion="insufficient")
    no_limit.with_user(tester).action_sign()

    env[MODEL_IR_MODEL_DATA]._update_xmlids(
        [{"xml_id": "sol_demo.demo_test_result_insufficient_basis", "record": no_limit, "noupdate": True}]
    )


def seed_warned_result(env):
    """A lead result of domestic water 5% under the limit of QCVN 01-1:2024/BYT, which the sanity check warns about:
    the tester sent it anyway, and it waits for the head of department with its warning."""
    if env.ref("sol_demo.demo_test_result_warned", raise_if_not_found=False):
        return
    tester = env.ref(TESTER)
    lead = env.ref(LEAD)
    request = _received_request(
        env, env.ref("sol_demo.demo_customer_an_phu"), [("Nước sau hệ thống lọc RO, điểm lấy RO-29", (lead,))]
    )
    warned = _enter(env, tester, _test(request.sample_ids, lead), value=0.0095, conclusion="pass")
    warned.with_user(tester).action_sign()
    env[MODEL_IR_MODEL_DATA]._update_xmlids(
        [{"xml_id": "sol_demo.demo_test_result_warned", "record": warned, "noupdate": True}]
    )


def _received_request(
    env,
    customer,
    samples,
    sample_type="sol_demo.demo_sample_type_domestic_water",
    physical_state="liquid",
    regulation="sol_demo.demo_regulation_qcvn_01_1_2024",
    **values,
):
    """A confirmed request of samples of the sample type compared with the regulation, given as (name, parameters),
    received in good condition and whose testing tasks are assigned to the demo tester."""
    request = env[MODEL_TEST_REQUEST].create(
        {
            "customer_id": customer.id,
            "sample_ids": [
                Command.create(
                    {
                        "customer_sample_name": name,
                        "sample_type_id": env.ref(sample_type).id,
                        "physical_state": physical_state,
                        "regulation_id": env.ref(regulation).id,
                        "test_ids": [Command.create({"parameter_id": parameter.id}) for parameter in parameters],
                    }
                )
                for name, parameters in samples
            ],
            **values,
        }
    )
    _receive(env, request)
    return request


def _receive(env, request):
    """Confirm the request, receive its samples in good condition and assign their testing tasks to the demo tester."""
    # A request from a paid order is confirmed with the order already.
    if request.status == "draft":
        request.action_confirm()
    # Staff record the physical state at handover.
    request.sample_ids.filtered(lambda sample: not sample.physical_state).physical_state = "liquid"
    request.sample_ids.with_user(env.ref("sol_demo.demo_res_users_sample_delivery_staff")).action_receive(
        2, env.ref("sol_laboratory.packaging_type_bottle"), "good"
    )
    hand_over(env, request.sample_ids)
    _scan(env, request.sample_ids)
    env[MODEL_TASK].search(
        [("document_model", "=", MODEL_SAMPLE_TEST), ("document_id", "in", request.sample_ids.test_ids.ids)]
    ).write(
        {
            "assignee_id": env.ref("sol_demo.demo_person_tester").id,
            "assigned_by_id": env.ref("sol_demo.demo_person_head_of_chemistry").id,
            "status": "assigned",
        }
    )


def hand_over(env, samples):
    """Sample delivery staff print the received samples' labels and hand each over to the departments that test it.
    The customer first signs the handover record of a sample its labels split into portions."""
    sign_split_samples(env, samples)
    samples._mark_labels_printed()
    handovers = env[MODEL_SAMPLE_HANDOVER].with_user(env.ref("sol_demo.demo_res_users_sample_delivery_staff"))
    for sample in samples:
        for department in sample._test_departments() - sample.handover_ids.department_id:
            handovers.hand_over(sample.ids, department.id)


def _scan(env, samples):
    """A person of each department the samples are handed over to scans their labels, which queues its testing tasks
    and puts the samples in their departments."""
    for handover in samples.handover_ids.sudo().filtered(lambda handover: not handover.received_at):
        person = env[MODEL_PERSON].search([("department_id", "=", handover.department_id.id)], limit=1)
        handover.write({"received_at": fields.Datetime.now(), "received_by_id": person.id})
    samples.filtered(lambda sample: sample.status == "received").sudo().status = "in_department"


def _test(sample, parameter):
    return sample.test_ids.filtered(lambda test: test.parameter_id == parameter)


def unlock_outside_accreditation(env, tests):
    """The Lab Head unlocks the tests the demo certificate does not cover, as their customers agreed in writing."""
    locked = tests.filtered("accreditation_locked")
    if locked:
        locked.with_user(env.ref(LAB_HEAD)).action_unlock_accreditation(
            "The customer agreed in writing to testing outside the accreditation scope."
        )


def seed_started_outside_accreditation(env):
    """The Lab Head unlocks the tests outside the accreditation scope whose testing the demo data already started."""
    started = env[MODEL_SAMPLE_TEST].search(
        [("accreditation_locked", "=", True), ("status", "in", ("testing", "result_entered"))]
    )
    unlock_outside_accreditation(env, started)


def _enter(env, user, test, conclusion: str | None = None, **values):
    """The user's result for the test, whose testing task moves to the user first when another person holds it, and
    which the Lab Head unlocks first when it is outside the accreditation scope; the conclusion is set only when the
    result is in the requested comparison."""
    unlock_outside_accreditation(env, test)
    task = test._testing_task() if test.status != "outsourced" else None
    person = env[MODEL_PERSON].search([("user_id", "=", user.id)], limit=1)
    if task and task.assignee_id != person:
        task.write({"assignee_id": person.id, "reassign_reason": "Measured by another person."})
    result = env[MODEL_TEST_RESULT].with_user(user).create({"sample_test_id": test.id, **values})
    if result.can_book_machine and result.available_machine_ids:
        result._book_machine(result.available_machine_ids[:1])
    if conclusion and result.comparison_requested:
        result.conclusion = conclusion
    return result
