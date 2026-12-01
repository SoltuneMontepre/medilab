"""Dates and times as notices write them: in the reader's time zone and without seconds."""

from odoo.tools import format_datetime


def notice_datetime(env, value):
    """The date and time in the language and time zone of the environment a notice is written in."""
    return format_datetime(env, value, tz=env.context.get("tz"), dt_format="short")
