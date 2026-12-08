"""Times in the operations' answers given in the person's time zone, so the model never converts them."""

import re
from datetime import datetime
from zoneinfo import ZoneInfo

# A UTC time as the API gives it, such as 2026-12-08T03:00:00+00:00.
UTC_TIME = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d+)?\+00:00$")


def localized(env, value):
    """A value with every UTC time in it given in the person's time zone."""
    if isinstance(value, dict):
        return {key: localized(env, item) for key, item in value.items()}
    if isinstance(value, list):
        return [localized(env, item) for item in value]
    if isinstance(value, str) and UTC_TIME.match(value):
        zone = ZoneInfo(env.user.tz or env.company.tz or "UTC")
        return datetime.fromisoformat(value).astimezone(zone).isoformat(timespec="minutes")
    return value
