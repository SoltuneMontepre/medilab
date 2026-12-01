from odoo.tools import SQL


# Test reports take the number of their letter, such as 00001.2612/KQ-VTT; the sequence is shipped without updates, so
# its format is set here. Reports already numbered keep their numbers, and the year's count goes on.
def migrate(cr, _version):
    cr.execute(
        SQL(
            "UPDATE ir_sequence sequence SET prefix = NULL, padding = 5, suffix = %s FROM ir_model_data data"
            " WHERE data.model = 'ir.sequence' AND data.res_id = sequence.id AND data.module = 'sol_laboratory'"
            " AND data.name = 'sequence_test_report'",
            ".%(y)s%(month)s/KQ-VTT",
        )
    )
