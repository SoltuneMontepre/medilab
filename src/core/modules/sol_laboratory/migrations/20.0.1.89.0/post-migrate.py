# Notices created longer ago than this when the bell arrives start read, so its first count shows recent ones only.
READ_AFTER_DAYS = 30


def migrate(cr, _version):
    # The bell counts a notice until it is opened or read. One created more than 30 days ago and never opened is marked
    # read, which leaves its first-seen time empty; a later run finds nothing more to mark.
    cr.execute(
        """
        UPDATE mail_notification notification
        SET portal_read_at = now() AT TIME ZONE 'utc'
        FROM mail_message message
        WHERE message.id = notification.mail_message_id
          AND notification.portal_read_at IS NULL
          AND notification.portal_seen_at IS NULL
          AND message.create_date < (now() AT TIME ZONE 'utc') - make_interval(days => %s)
        """,
        (READ_AFTER_DAYS,),
    )
