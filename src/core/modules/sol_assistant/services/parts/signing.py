"""The signing step of a document with an approval chain: what the person would be refused before they are asked for
their signing code, found by the checks the document's Sign, Approve and Send for Approval buttons run, and the mark
of a turn of the assistant, inside which nothing signs. The assistant never signs: the person does, in the document's
own signing dialog."""

import contextlib
from contextvars import ContextVar

from odoo.exceptions import AccessError, UserError

from odoo.addons.sol_laboratory.constants.models import MODEL_PERSON

# True while the call being served is a turn of the assistant.
ASSISTANT_TURN = ContextVar("medilab_assistant_turn", default=False)
EVENT_SIGN = "sign"


class SigningInsideTurn(UserError):
    """A signing method was reached inside a turn of the assistant; only the person signs, on the document."""


@contextlib.contextmanager
def assistant_turn():
    """Serve the block as a turn of the assistant, so that signing methods can refuse inside it.

    with assistant_turn():
        in_assistant_turn()  # True
    """
    token = ASSISTANT_TURN.set(True)
    try:
        yield
    finally:
        ASSISTANT_TURN.reset(token)


def in_assistant_turn():
    """Whether the call being served is inside a turn of the assistant; False outside `assistant_turn()`."""
    return ASSISTANT_TURN.get()


def missing_setup(env, person):
    """What the person must set up before they sign anything, in their words: a signature image and a signing
    authenticator, each when they have none."""
    needs = []
    if not person.has_signature:
        needs.append(env._("A signature kept on My Signature"))
    if not person.has_signing_authenticator:
        needs.append(env._("A signing authenticator set up on My Signature"))
    return needs


def signing_level(env, record, person):
    """The name of the level the person signs the record at now; refuses, as the document's button does before its
    code step, what would refuse the signature."""
    if not hasattr(record, "_approval_check_actor"):
        raise UserError(env._("This document is not signed through an approval chain."))
    if not person:
        raise UserError(env._("Only a person of the laboratory signs a document."))
    # The document's own check before its code step, such as a result that has no value yet.
    check_signable = getattr(record, "_check_signable", None)
    if callable(check_signable):
        check_signable()
    level = record._approval_check_actor()
    person._signing_check_ready()
    return level.name or ""


def signing_step(env, record):
    """Where the person stands before signing the record, without signing it: the level they would sign at, whether
    the signing dialog can open, the message of what refuses the signature anyway, and what they must set up first.
    The checks are those the document's button runs before it asks for the code: the document's own, such as a
    result without a value, the level and role of the person, and their signature image and authenticator.

    {"model": "medilab.test.result", "id": 12, "title": "PTN.26.12.0037 · Lead (Pb)", "level": "Head of department",
     "ready": False, "blocked": "Keep your signature on My Signature before signing.",
     "needs": ["A signature kept on My Signature"]}
    """
    record = record.with_env(env)
    step = {
        "model": record._name,
        "id": record.id,
        "title": "",
        "level": "",
        "ready": False,
        "blocked": None,
        "needs": [],
    }
    person = env[MODEL_PERSON]._current()
    try:
        record.ensure_one()
        record.check_access("read")
        step["title"] = record.display_name or ""
        step["needs"] = missing_setup(env, person) if person else []
        step["level"] = signing_level(env, record, person)
    except (UserError, AccessError) as refusal:
        step["blocked"] = str(refusal.args[0] if refusal.args else refusal)
        return step
    step["ready"] = True
    return step


def signing_answer(env, record):
    """What a sign operation answers for the document the person signs: its signing step, and the document named
    under `sign`, by which the turn keeps the action signing and opens the document's own signing dialog.

    {"sign": {"model": "medilab.test.result", "id": 12}, "model": "medilab.test.result", "id": 12, "ready": True, ...}
    """
    step = signing_step(env, record)
    return {**step, "sign": {"model": step["model"], "id": step["id"]}}


def dialog_event(step):
    """What the client needs to open the document's own signing dialog, from a signing step.

    {"type": "sign", "model": "medilab.test.result", "id": 12, "title": "PTN.26.12.0037 · Lead (Pb)",
     "blocked": None}
    """
    return {
        "type": EVENT_SIGN,
        "model": step["model"],
        "id": step["id"],
        "title": step.get("title", ""),
        "blocked": step["blocked"],
    }
