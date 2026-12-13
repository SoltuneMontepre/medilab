from .demo_orders import seed_request_orders
from .demo_plan_revisions import _seed_scenario
from odoo.addons.sol_laboratory.constants.models import MODEL_MACHINE_BOOKING_PREEMPT

PREEMPTION_REASON = "Lô hàng xuất khẩu cần kết quả khẩn để thông quan; mẫu thường được xếp lịch lại."


def seed_preemptions(env):
    """The GC-01 example of the scheduling spec on GC-05, once the Lab Head acted: urgent X needs the interval of Z, a
    normal test, and no other interval is left before their due date, so the Lab Head preempted Z for X. X took Z's
    slot; Z went back to the plan, which finds it no slot before its due date, so the order Sales confirmed it from
    shows how many tests were displaced and the earliest return date, and its salesperson was told. GC-02 shows the
    same work before the Lab Head preempts anything."""
    if env.ref("sol_demo.demo_machine_gc_5", raise_if_not_found=False):
        return
    _seed_scenario(
        env,
        5,
        "Profenofos",
        "LAB-GC-05",
        "Foods of plant origin — Determination of profenofos residues by gas chromatography",
        "Lý Thị Hồng",
        ("Bắp cải VinEco 1 kg, lô 2501", "Bắp cải VinEco 1 kg, lô 2502", "Bắp cải VinEco 1 kg, lô 2503"),
        False,
        False,
        False,
    )
    # The orders Sales confirmed the requests from, so the salesperson hears of the preemption.
    seed_request_orders(env)
    booking = env.ref("sol_demo.demo_sample_test_gc_5_z").booking_ids.filtered(lambda item: item.status == "scheduled")
    preempt = env[MODEL_MACHINE_BOOKING_PREEMPT].with_user(env.ref("sol_demo.demo_res_users_lab_head"))
    preempt.create(
        {
            "booking_id": booking.id,
            "priority_test_id": env.ref("sol_demo.demo_sample_test_gc_5_urgent").id,
            "reason": PREEMPTION_REASON,
        }
    ).action_confirm()
