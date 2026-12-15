"""The operations that read the application guide and the help topics, and give a turn the operations of another
area."""

import re

from odoo.tools.translate import LazyTranslate

from odoo.addons.sol_assistant.constants.guide import CATEGORY_ALWAYS, HELP_TOPICS, TOOLS_MORE
from odoo.addons.sol_assistant.constants.operations import TIER_READ
from odoo.addons.sol_assistant.services.guide.index import categories, guide_text, help_index, help_text, parts
from odoo.addons.sol_assistant.services.guide.keywords import Words
from odoo.addons.sol_assistant.services.guide.selection import candidates, may_read
from odoo.addons.sol_assistant.services.lookup import fold
from odoo.addons.sol_assistant.services.operations import OperationRefused, assistant_operation, installed

_lt = LazyTranslate(__name__)

GUIDE_READ = "guide.read"

# Words a help topic's title shares with any question, which say nothing of what it is about.
COMMON_WORDS = {"what", "how", "who", "when", "does", "can", "the", "and", "for", "with", "from", "that", "this", "are"}

# The methods and fields of the models this file calls, which the assistant's self-check finds on the models.
USES = []


@assistant_operation(
    GUIDE_READ,
    "Read a part of MediLab's application guide that you were not given, by its id: how an area works, its rules and "
    "its words, or what a role does.",
    {
        "type": "object",
        "properties": {"part": {"type": "string", "enum": sorted(parts())}},
        "required": ["part"],
        "additionalProperties": False,
    },
    TIER_READ,
    category=CATEGORY_ALWAYS,
    label=_lt("Reading the guide"),
    done_label=_lt("Read the guide"),
)
def read_guide(env, arguments):
    part = parts()[arguments["part"]]
    if not installed(part["module"])(env) or not may_read(env, part):
        raise OperationRefused(env._("This part of the guide is about something you do not work on."))
    return {"title": part["title"], "text": guide_text(part["file"])}


def score(topic, words):
    """How well a help topic answers the words: each keyword in them counts its words, and each word its title shares
    with them half."""
    found = sum(len(keyword.split()) for keyword in words.found(topic["keywords"]))
    title = set(re.findall(r"\w{3,}", fold(topic["title"]))) - COMMON_WORDS
    return found + 0.5 * len(title & set(re.findall(r"\w{3,}", words.folded)))


@assistant_operation(
    "help.find",
    "Find how MediLab works: the help topics that answer the person's question, in English or Vietnamese, with their "
    "text. Pass the question's words. It answers no topic when none fits: then say you do not know.",
    {
        "type": "object",
        "properties": {"words": {"type": "string"}},
        "required": ["words"],
        "additionalProperties": False,
    },
    TIER_READ,
    category=CATEGORY_ALWAYS,
    label=_lt("Looking up how MediLab works"),
    done_label=_lt("Looked up how MediLab works"),
)
def find_help(env, arguments):
    words = Words(arguments["words"])
    topics = [topic for topic in help_index()["topics"] if installed(topic.get("module", "sol_assistant"))(env)]
    scored = sorted(((score(topic, words), topic) for topic in topics), key=lambda pair: -pair[0])
    return {
        "topics": [
            {"title": topic["title"], "text": help_text(topic["file"]), "sources": topic["sources"]}
            for found, topic in scored[:HELP_TOPICS]
            if found >= 1
        ]
    }


@assistant_operation(
    TOOLS_MORE,
    "Be given the operations and the guide of another of MediLab's areas, by its id, when the person asks for "
    "something in it. Call it alone; the operations come with its answer.",
    {
        "type": "object",
        "properties": {"area": {"type": "string", "enum": sorted(categories())}},
        "required": ["area"],
        "additionalProperties": False,
    },
    TIER_READ,
    category=CATEGORY_ALWAYS,
    label=_lt("Opening another area"),
    done_label=_lt("Opened another area"),
)
def more_tools(env, arguments):
    if arguments["area"] not in candidates(env):
        raise OperationRefused(env._("This area is not one you work on, or it is not installed."))
    return {"area": arguments["area"], "given": True}
