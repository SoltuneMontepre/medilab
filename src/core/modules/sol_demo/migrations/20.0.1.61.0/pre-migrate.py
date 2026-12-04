def migrate(cr, _version):
    # The upgrade gives demo samples the expected sampling an order keeps, which counts their handover lines again.
    # Their counts are kept first, so that post-migrate gives a signed line back what the customer signed and a draft
    # line the actual count staff entered.
    cr.execute("DROP TABLE IF EXISTS sol_demo_handover_line_counts")
    cr.execute(
        """
        CREATE TABLE sol_demo_handover_line_counts AS
        SELECT id, expected_count, actual_count, extra_count, missing_count
          FROM medilab_handover_record_sample
        """
    )
