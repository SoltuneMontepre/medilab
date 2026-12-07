"""The daily limits of the assistant's use, by person and for the laboratory."""

import math
from dataclasses import dataclass
from datetime import date

from odoo import fields

from odoo.addons.sol_assistant.constants.assistant import CACHE_READ_SHARE
from odoo.addons.sol_assistant.constants.models import MODEL_ASSISTANT_USAGE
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


def usage(env, limits: DailyLimits | None = None):
    """How much of today's limits is used: the person's own and the laboratory's, as percentages."""
    limits = limits or daily_limits(env)
    person, laboratory = env[MODEL_ASSISTANT_USAGE]._used(limits.day, env.uid)
    return {"person": share(person, limits.person), "laboratory": share(laboratory, limits.laboratory)}


def refusal(env, limits: DailyLimits):
    """Why the person may not use the assistant today, or None while both limits leave room."""
    person, laboratory = env[MODEL_ASSISTANT_USAGE]._used(limits.day, env.uid)
    if limits.person and person >= limits.person:
        return env._("You reached your daily limit of the assistant. It answers again tomorrow.")
    if limits.laboratory and laboratory >= limits.laboratory:
        return env._("The laboratory reached its daily limit of the assistant. It answers again tomorrow.")
    return None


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
