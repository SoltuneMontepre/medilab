"""Times in the operations' answers given in the person's time zone, so the model never converts them."""

import re
from datetime import date, datetime
from typing import overload
from zoneinfo import ZoneInfo

from odoo import fields

# A UTC time as the API gives it, such as 2026-12-08T03:00:00+00:00.
UTC_TIME = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d+)?\+00:00$")


def required_datetime(value) -> datetime:
    """A date and time MediLab keeps, as a datetime; the caller has made sure there is one."""
    found = fields.Datetime.to_datetime(value)
    if found is None:
        raise ValueError(f"{value!r} is not a date and time.")
    return found


def required_date(value) -> date:
    """A day the person gave as YYYY-MM-DD, as a date; ValueError when it is not one."""
    found = fields.Date.to_date(value)
    if found is None:
        raise ValueError(f"{value!r} is not a date.")
    return found


@overload
def localized(env, value: dict) -> dict: ...


@overload
def localized(env, value: list) -> list: ...


@overload
def localized[T](env, value: T) -> T: ...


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
