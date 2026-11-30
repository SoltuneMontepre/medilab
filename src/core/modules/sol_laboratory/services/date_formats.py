"""Date patterns that follow the language's own date format."""

import re

from odoo.tools.misc import babel_locale_parse, get_lang, posix_to_ldml


def day_month_format(env):
    """The language's date format without its year, as a Babel pattern: MM/dd in English, dd/MM in Vietnamese."""
    lang = get_lang(env)
    pattern = posix_to_ldml(lang.date_format, locale=babel_locale_parse(lang.code))
    # ponytail: drops a leading or trailing year only; a format with the year between day and month keeps it.
    parts = re.split(r"(\W+)", pattern)
    if "y" in parts[0]:
        parts = parts[2:]
    elif "y" in parts[-1]:
        parts = parts[:-2]
    return "".join(parts)
