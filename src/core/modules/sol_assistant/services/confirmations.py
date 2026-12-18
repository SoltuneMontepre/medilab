"""The words the system uses in the sentence that confirms a change, so the person reads what MediLab holds, not what
the model wrote."""

from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

from babel.dates import format_date

from odoo.tools.misc import babel_locale_parse


def spoken_time(env, value):
    """A stored UTC time as the person says it: today or tomorrow at a time, else its date and time."""
    zone = ZoneInfo(env.user.tz or env.company.tz or "UTC")
    local = value.replace(tzinfo=UTC).astimezone(zone)
    today = datetime.now(zone).date()
    clock = local.strftime("%H:%M")
    if local.date() == today:
        return env._("today at %s", clock)
    if local.date() == today + timedelta(days=1):
        return env._("tomorrow at %s", clock)
    day = format_date(local.date(), format="medium", locale=str(babel_locale_parse(env.lang or "en_US")))
    return env._("%(day)s at %(time)s", day=day, time=clock)
