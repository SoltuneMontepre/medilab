from odoo.tools import SQL

# The open statuses of a task; an open collection task keeps its samples collecting.
OPEN_STATUSES = ("open", "assigned", "in_progress")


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
                                                  AND task_type.code = 'sample_collection'
                  JOIN stranded ON stranded.request_id = task.document_id
                 WHERE task.document_model = 'medilab.test.request'
                   AND task.status = 'done'
                   AND task.assignee_id IS NOT NULL
                   AND NOT EXISTS (
                       SELECT 1
                         FROM medilab_task other
                        WHERE other.type_id = task.type_id
                          AND other.document_model = task.document_model
                          AND other.document_id = task.document_id
                          AND other.status IN %(open)s
                   )
                 ORDER BY task.document_id, task.id DESC
            )
            UPDATE medilab_task task SET status = 'in_progress', done_at = NULL FROM latest WHERE task.id = latest.id
            """,
            open=OPEN_STATUSES,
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
                                                     AND task_type.code = 'sample_collection'
                    WHERE task.status IN %(open)s
                      AND (
                          (task.document_model = 'medilab.test.request' AND task.document_id = sample.request_id)
                          OR (task.document_model = 'medilab.sample' AND task.document_id = sample.id)
                      )
               )
            """,
            open=OPEN_STATUSES,
        )
    )
