from odoo.tools import SQL

from odoo.addons.sol_laboratory.constants.models import MODEL_SAMPLE, MODEL_TEST_REQUEST
from odoo.addons.sol_laboratory.constants.tasks import FINAL_STATUSES, SAMPLE_COLLECTION_CODE
from odoo.addons.sol_laboratory.services.translations import reload_vietnamese

# Records whose Vietnamese changed: a collecting sample's banner points to Samples Arrived on its test request.
CHANGED = [("ir.ui.view", "view_medilab_sample_form")]


# A collection task finished while its signed samples were still on their way left them collecting for good. Its last
# finished task of the request opens again, so its collector receives them with Samples Arrived; a collecting sample no
# signed record lists, of a request without an open collection, goes back to expected and waits for another collection.
def migrate(cr, _version):
    cr.execute(
        SQL(
            """
            WITH stranded AS (
                SELECT DISTINCT sample.request_id
                  FROM medilab_sample sample
                  JOIN medilab_handover_record_sample line ON line.sample_id = sample.id AND line.condition = 'good'
                  JOIN medilab_handover_record record ON record.id = line.record_id AND record.status = 'signed'
                 WHERE sample.status = 'collecting'
            ), latest AS (
                SELECT DISTINCT ON (task.document_id) task.id
                  FROM medilab_task task
                  JOIN medilab_task_type task_type ON task_type.id = task.type_id
                                                  AND task_type.code = %(collection)s
                  JOIN stranded ON stranded.request_id = task.document_id
                 WHERE task.document_model = %(request)s
                   AND task.status = 'done'
                   AND task.assignee_id IS NOT NULL
                   AND NOT EXISTS (
                       SELECT 1
                         FROM medilab_task other
                        WHERE other.type_id = task.type_id
                          AND other.document_model = task.document_model
                          AND other.document_id = task.document_id
                          AND other.status NOT IN %(final)s
                   )
                 ORDER BY task.document_id, task.id DESC
            )
            UPDATE medilab_task task SET status = 'in_progress', done_at = NULL FROM latest WHERE task.id = latest.id
            """,
            final=FINAL_STATUSES,
            collection=SAMPLE_COLLECTION_CODE,
            request=MODEL_TEST_REQUEST,
        )
    )
    cr.execute(
        SQL(
            """
            UPDATE medilab_sample sample SET status = 'expected'
             WHERE sample.status = 'collecting'
               AND NOT EXISTS (
                   SELECT 1
                     FROM medilab_handover_record_sample line
                     JOIN medilab_handover_record record ON record.id = line.record_id AND record.status = 'signed'
                    WHERE line.sample_id = sample.id AND line.condition = 'good'
               )
               AND NOT EXISTS (
                   SELECT 1
                     FROM medilab_task task
                     JOIN medilab_task_type task_type ON task_type.id = task.type_id
                                                     AND task_type.code = %(collection)s
                    WHERE task.status NOT IN %(final)s
                      AND (
                          (task.document_model = %(request)s AND task.document_id = sample.request_id)
                          OR (task.document_model = %(sample)s AND task.document_id = sample.id)
                      )
               )
            """,
            final=FINAL_STATUSES,
            collection=SAMPLE_COLLECTION_CODE,
            request=MODEL_TEST_REQUEST,
            sample=MODEL_SAMPLE,
        )
    )
    reload_vietnamese(cr, "sol_laboratory", CHANGED)
