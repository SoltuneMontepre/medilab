"""The daily limits of the assistant's use, by person and for the laboratory."""

import math
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from babel.dates import format_skeleton, format_time

from odoo import fields
from odoo.tools.misc import babel_locale_parse

from odoo.addons.sol_assistant.constants.assistant import CACHE_READ_SHARE
from odoo.addons.sol_assistant.constants.limits import NEAR_SHARE, REQUEST_REQUESTED, SCOPE_LABORATORY, SCOPE_PERSON
from odoo.addons.sol_assistant.constants.models import MODEL_ASSISTANT_LIMIT_REQUEST, MODEL_ASSISTANT_USAGE
from odoo.addons.sol_laboratory.constants.models import MODEL_PERSON, MODEL_RES_CONFIG_SETTINGS, MODEL_RES_USERS


@dataclass(frozen=True)
class DailyLimits:
    """The person's company day and the tokens they and the laboratory may use on it; 0 turns a limit off."""

    day: date
    person: int
    laboratory: int


def company_day(env):
    """Today in the company's time zone; use is counted by the company's day."""
    return fields.Date.context_today(env[MODEL_RES_USERS].with_context(tz=env.company.tz or "UTC"))


def daily_limits(env) -> DailyLimits:
    """Today's limits of the person: their own limit when an administrator set one, else the laboratory's limit per
    person, and the laboratory's."""
    settings = env[MODEL_RES_CONFIG_SETTINGS]
    # sudo: the person's own limit is a field only administrators read.
    person = env[MODEL_PERSON].sudo().search([("user_id", "=", env.uid)], limit=1)
    own = person.assistant_daily_tokens if person.assistant_own_limit else None
    return DailyLimits(
        day=company_day(env),
        person=own if own is not None else settings._get_parameter("assistant_daily_tokens_per_person"),
        laboratory=settings._get_parameter("assistant_daily_tokens_laboratory"),
    )


def share(used, limit):
    """The share of a limit used, as a whole percentage up to 100; None while the limit is off."""
    return min(100, used * 100 // limit) if limit else None


def resets_at(env, day):
    """When the count of a company day starts again: the company's next midnight, in UTC."""
    midnight = datetime.combine(day + timedelta(days=1), time.min, tzinfo=ZoneInfo(env.company.tz or "UTC"))
    return midnight.astimezone(UTC).replace(tzinfo=None)


def spoken_reset(env, value):
    """When a count starts again, in the person's time zone, as the panel writes it: the day and month, then the
    time, such as "Dec 9, 12:00 AM"."""
    local = value.replace(tzinfo=UTC).astimezone(ZoneInfo(env.user.tz or env.company.tz or "UTC")).replace(tzinfo=None)
    locale = str(babel_locale_parse(env.lang or "en_US"))
    return f"{format_skeleton('MMMd', local, locale=locale)}, {format_time(local, format='short', locale=locale)}"


def todays_request(env, day):
    """The person's latest request for more of the day, or an empty recordset."""
    return env[MODEL_ASSISTANT_LIMIT_REQUEST].search([("user_id", "=", env.uid), ("day", "=", day)], limit=1)


def request_values(request):
    """A request for more as the panel is given it, or None without one."""
    return {"id": request.id, "state": request.state} if request else None


def usage(env, limits: DailyLimits | None = None):
    """How much of today's limits is used, the person's own and the laboratory's, as percentages; the person's tokens
    of the day, their limit, None while it is off, and when the count starts again, in UTC; whether the person is near
    their limit, their request for more of the day and whether they can ask for more."""
    limits = limits or daily_limits(env)
    person, laboratory = env[MODEL_ASSISTANT_USAGE]._used(limits.day, env.uid)
    person_share = share(person, limits.person)
    request = todays_request(env, limits.day)
    return {
        "person": person_share,
        "laboratory": share(laboratory, limits.laboratory),
        "used": person,
        "limit": limits.person or None,
        "resets_at": fields.Datetime.to_string(resets_at(env, limits.day)),
        "near": person_share is not None and person_share >= NEAR_SHARE,
        "request": request_values(request),
        "can_request": bool(limits.person) and request.state != REQUEST_REQUESTED,
    }


def reached(env, limits: DailyLimits):
    """The limit the person or the laboratory is past, what is used of it, when its count starts again, the person's
    request for more of the day and whether they can ask for more, with the sentence they are answered with; None
    while both limits leave room."""
    person, laboratory = env[MODEL_ASSISTANT_USAGE]._used(limits.day, env.uid)
    if limits.person and person >= limits.person:
        scope, used, limit = SCOPE_PERSON, person, limits.person
    elif limits.laboratory and laboratory >= limits.laboratory:
        scope, used, limit = SCOPE_LABORATORY, laboratory, limits.laboratory
    else:
        return None
    request = todays_request(env, limits.day)
    resets = resets_at(env, limits.day)
    again = spoken_reset(env, resets)
    if scope == SCOPE_LABORATORY:
        message = env._(
            "The laboratory reached its daily limit of the assistant. The count starts again at %(again)s. If the "
            "laboratory needs more today, tell an administrator, who can raise its limit in the settings.",
            again=again,
        )
    elif request.state == REQUEST_REQUESTED:
        message = env._(
            "You reached your daily limit of the assistant. Your count starts again at %(again)s. Your request for "
            "more is waiting for an administrator.",
            again=again,
        )
    else:
        message = env._(
            "You reached your daily limit of the assistant. Your count starts again at %(again)s. If you need more "
            "today, you can ask an administrator for more.",
            again=again,
        )
    return {
        "scope": scope,
        "used": used,
        "limit": limit,
        "resets_at": fields.Datetime.to_string(resets),
        "request": request_values(request),
        "can_request": scope == SCOPE_PERSON and request.state != REQUEST_REQUESTED,
        "message": message,
    }


def counted(usage_of_call):
    """The tokens a call of the model counts on the limits: what it read and wrote, with what it read from the prompt
    cache counted at the share Bedrock bills for it."""
    return (
        usage_of_call["input"]
        + usage_of_call["cache_write"]
        + usage_of_call["output"]
        + math.ceil(usage_of_call["cache_read"] / CACHE_READ_SHARE)
    )


def count(env, day, tokens):
    """Count tokens on the person's use of the day."""
    if tokens:
        # sudo: use is counted by the turn, and no person writes it.
        env[MODEL_ASSISTANT_USAGE].sudo()._add(env.uid, day, tokens)
