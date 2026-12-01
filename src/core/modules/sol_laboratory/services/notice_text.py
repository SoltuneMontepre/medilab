"""Texts as notices write them: dates and times in the reader's time zone and without seconds, sentences as HTML."""

from markupsafe import Markup

from odoo.tools import format_datetime


def notice_datetime(env, value):
    """The date and time in the language and time zone of the environment a notice is written in."""
    return format_datetime(env, value, tz=env.context.get("tz"), dt_format="short")


def notice_html(text):
    """The text of a notice as HTML: a message body is already HTML, a sentence becomes a paragraph."""
    if isinstance(text, Markup):
        return text
    return Markup("<p>%s</p>") % (text or "")
