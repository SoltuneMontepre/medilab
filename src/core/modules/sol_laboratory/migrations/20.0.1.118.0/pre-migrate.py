def migrate(cr, _version):
    # Results are entered by kind. A free text result becomes a description, which prints its text as before; a number
    # becomes a measured value. The column is made and filled here, so the upgrade keeps the kinds and does not suggest
    # them again from today's catalog.
    cr.execute("ALTER TABLE medilab_test_result ADD COLUMN IF NOT EXISTS result_kind varchar")
    cr.execute(
        """
        UPDATE medilab_test_result
           SET result_kind = CASE
                   WHEN EXISTS (SELECT 1 FROM jsonb_each_text(value_text) text WHERE btrim(text.value) <> '')
                       THEN 'descriptive'
                   WHEN value IS NOT NULL THEN 'measured'
               END
         WHERE result_kind IS NULL
        """
    )
