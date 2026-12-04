from odoo import api
from odoo.api import SUPERUSER_ID

from odoo.addons.sol_laboratory.constants.models import MODEL_MACHINE_BOOKING, MODEL_SAMPLE_TEST, MODEL_TASK
from odoo.addons.sol_laboratory.constants.tasks import TESTING_ACTION
from odoo.addons.sol_laboratory.models.testing.machine_booking import ACTIVE_STATUSES

# The further a testing task is, the more of its test's work it holds.
PROGRESS = ("in_progress", "assigned", "open")


def migrate(cr, _version):
    # Demo data gave a received sample test a second open testing task, which another tester could claim. A test keeps
    # the task holding its scheduled or running booking, otherwise the furthest, then the oldest; the others are
    # cancelled, the test follows the kept task's assignee and the departments replan.
    env = api.Environment(cr, SUPERUSER_ID, {})
    tasks = env[MODEL_TASK]
    open_tasks = tasks.search(tasks._system_tasks_domain(MODEL_SAMPLE_TEST, TESTING_ACTION), order="id")
    by_test = {}
    for task in open_tasks:
        by_test[task.document_id] = by_test.get(task.document_id, tasks) | task
    kept = extra = tasks
    for test_tasks in by_test.values():
        first = min(
            test_tasks,
            key=lambda task: (
                not task.booking_ids.filtered(lambda booking: booking.status in ACTIVE_STATUSES),
                PROGRESS.index(task.status) if task.status in PROGRESS else len(PROGRESS),
                task.id,
            ),
        )
        if len(test_tasks) > 1:
            kept |= first
            extra |= test_tasks - first
    if extra:
        extra.write({"status": "cancelled"})
        env[MODEL_SAMPLE_TEST]._follow_assignment(kept)
        env[MODEL_MACHINE_BOOKING]._plan(extra.department_id | kept.department_id)
