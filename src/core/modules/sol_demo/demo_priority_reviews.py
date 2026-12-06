from datetime import timedelta

from odoo import fields
from odoo.fields import Command

from .demo_orders import _product, _xml_id
from .demo_quotations import LEAD_PRICE, SALES, _quotable_order, _sales_tax
from odoo.addons.sol_commerce.constants.models import MODEL_PRIORITY_REVIEW
from odoo.addons.sol_commerce.constants.priority import REVIEW_ACTION
from odoo.addons.sol_laboratory.constants.models import MODEL_TASK, MODEL_TEST_REQUEST

LAB_HEAD = "sol_demo.demo_res_users_lab_head"
SAFE_NOTE = "Ca tăng ca thứ Tư đã được ghi nhận, các mẫu khác vẫn kịp hạn."
REFUSED_NOTE = "Máy GC đã kín lịch tuần này; xin đề xuất ngày sớm nhất cho khách hàng."
SHIFT = timedelta(hours=4)


def seed_priority_reviews(env):
    """A priority request for each answer of the schedule check: one that fits the schedule, which Sales accepts or
    declines alone; one that moves other work in time and one that affects other customers, both waiting for the Head
    of Laboratory; and one the laboratory cannot meet, with its earliest date. Two accepted priority orders show both
    approval paths. The demo's runs are where seed_plan_revisions put them, so the reviews list those tests."""
    if env.ref("sol_demo.demo_sale_order_priority_fits", raise_if_not_found=False):
        return
    if not env.ref("sol_demo.demo_sample_test_gc_2_z", raise_if_not_found=False):
        return
    lead = _product(env, "parameter_id", env.ref(LEAD_PRICE).parameter_id.id)
    tax = _sales_tax(env, 10)
    requests = env[MODEL_TEST_REQUEST]
    today = fields.Date.today()
    orders = {}
    for name in ("fits", "safe", "risk", "infeasible", "refused", "accepted_direct", "accepted_review"):
        order = _quotable_order(env, lead, tax, advance_method="bank_transfer", advance_mode="full")
        priority_date = requests._date_after_working_days(today, order.turnaround_days + 1)
        order.write({"requested_date": priority_date, "priority_request": "requested"})
        orders[name] = order

    _checked(orders["fits"], "no_impact", orders["fits"].requested_date)
    _review(env, orders["safe"], "safe_displacement", _rows(env, ("gc_3_z", "gc_3_y"), "shifted"))
    _review(
        env,
        orders["risk"],
        "commitment_or_deadline_risk",
        _rows(env, ("gc_2_z",), "commitment") + _rows(env, ("gc_2_y",), "at_risk"),
    )
    infeasible = orders["infeasible"]
    _checked(infeasible, "infeasible", requests._date_after_working_days(infeasible.requested_date, 3))
    refused = orders["refused"]
    review = _review(env, refused, "commitment_or_deadline_risk", _rows(env, ("gc_2_z",), "commitment"))
    _decide(env, review, "refused", REFUSED_NOTE)
    _checked(refused, "commitment_or_deadline_risk", requests._date_after_working_days(refused.requested_date, 2))

    direct = orders["accepted_direct"]
    _checked(direct, "no_impact", direct.requested_date)
    reviewed = orders["accepted_review"]
    review = _review(env, reviewed, "safe_displacement", _rows(env, ("gc_3_z",), "shifted"))
    _decide(env, review, "approved", SAFE_NOTE)
    # The demo's slots change with the day it is installed, so the accepted requests are written as Sales leaves them.
    for order, path in ((direct, "direct"), (reviewed, "lab_head_review")):
        order.write(
            {
                "priority_request": "accepted",
                "committed_date": order.requested_date,
                "priority_approval_path": path,
                "priority_approved_by_id": review.decided_by_id.id if path == "lab_head_review" else False,
                "priority_approved_at": review.decided_at if path == "lab_head_review" else False,
            }
        )
        order._sync_priority()

    for name, order in orders.items():
        _xml_id(env, f"demo_sale_order_priority_{name}", order)


def _decide(env, review, status, note):
    """The Head of Laboratory's decision on the review, told to Sales on the order."""
    review.write(
        {
            "status": status,
            "decision_note": note,
            "decided_by_id": env.ref(LAB_HEAD).id,
            "decided_at": fields.Datetime.now(),
        }
    )
    env[MODEL_TASK]._close_for_document(review, REVIEW_ACTION)
    review.order_id._priority_review_decided(review)


def _checked(order, impact, earliest):
    """Keep the answer of a schedule check as Sales would leave it."""
    order._store_priority_assessment({"impact": impact, "date": earliest})


def _review(env, order, impact, moves):
    """Ask the Head of Laboratory to review the order, with its own tests as the simulation places them and the moves
    given."""
    result = order._priority_assessment()
    incoming = [row for row in result["rows"] if row["kind"] == "incoming"]
    _checked(order, impact, order.requested_date)
    reviews = env[MODEL_PRIORITY_REVIEW].sudo()
    review = reviews.create(
        {
            "order_id": order.id,
            "requested_by_id": env.ref(SALES).id,
            "requested_date": order.requested_date,
            "earliest_date": order.requested_date,
            "impact": impact,
            "move_ids": [Command.create(values) for values in reviews._move_values(incoming)]
            + [Command.create(values) for values in moves],
        }
    )
    review._create_task()
    order.sudo().write({"priority_review_status": "pending"})
    return review


def _rows(env, keys, kind):
    """A review row for each demo test of seed_plan_revisions, moved one run later."""
    rows = []
    for key in keys:
        test = env.ref(f"sol_demo.demo_sample_test_{key}")
        booking = test.booking_ids.filtered(lambda item: item.status in ("proposed", "scheduled") and item.starts_at)[
            :1
        ]
        rows.append(
            {
                "kind": kind,
                "label": test.display_name,
                "department_id": booking.department_id.id,
                "sample_test_id": test.id,
                "booking_id": booking.id,
                "previous_machine_id": booking.machine_id.id,
                "previous_starts_at": booking.starts_at,
                "previous_ends_at": booking.ends_at,
                "machine_id": booking.machine_id.id,
                "starts_at": booking.starts_at + SHIFT,
                "ends_at": booking.ends_at + SHIFT,
                "due_date": test.due_date,
            }
        )
    return rows
