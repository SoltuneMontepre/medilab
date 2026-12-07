"""The daily limits of the assistant's use, by person and for the laboratory."""

from odoo import fields

from odoo.addons.sol_assistant.constants.models import MODEL_ASSISTANT_USAGE
from odoo.addons.sol_laboratory.constants.models import MODEL_PERSON, MODEL_RES_CONFIG_SETTINGS, MODEL_RES_USERS


def company_day(env):
    """Today in the company's time zone; use is counted by the company's day."""
    return fields.Date.context_today(env[MODEL_RES_USERS].with_context(tz=env.company.tz or "UTC"))


def person_limit(env):
    """The tokens the person may use in a day: their own limit when an administrator set one, else the laboratory's
    limit per person. 0 turns the limit off."""
    # sudo: the person's own limit is a field only administrators read.
    person = env[MODEL_PERSON].sudo().search([("user_id", "=", env.uid)], limit=1)
    if person.assistant_own_limit:
        return person.assistant_daily_tokens
    return env[MODEL_RES_CONFIG_SETTINGS]._get_parameter("assistant_daily_tokens_per_person")


def laboratory_limit(env):
    return env[MODEL_RES_CONFIG_SETTINGS]._get_parameter("assistant_daily_tokens_laboratory")


def share(used, limit):
    """The share of a limit used, as a whole percentage up to 100; None while the limit is off."""
    return min(100, used * 100 // limit) if limit else None


def usage(env):
    """How much of today's limits is used: the person's own and the laboratory's, as percentages."""
    day = company_day(env)
    used = env[MODEL_ASSISTANT_USAGE]
    return {
        "person": share(used._used(day, env.uid), person_limit(env)),
        "laboratory": share(used._used(day), laboratory_limit(env)),
    }


def refusal(env):
    """Why the person may not use the assistant today, or None while both limits leave room."""
    day = company_day(env)
    usage = env[MODEL_ASSISTANT_USAGE]
    limit = person_limit(env)
    if limit and usage._used(day, env.uid) >= limit:
        return env._("You reached your daily limit of the assistant. It answers again tomorrow.")
    laboratory = laboratory_limit(env)
    if laboratory and usage._used(day) >= laboratory:
        return env._("The laboratory reached its daily limit of the assistant. It answers again tomorrow.")
    return None


def count(env, tokens):
    """Count the tokens of a message on the person's use of the day."""
    if tokens:
        # sudo: use is counted by the turn, and no person writes it.
        env[MODEL_ASSISTANT_USAGE].sudo()._add(env.uid, company_day(env), tokens)
