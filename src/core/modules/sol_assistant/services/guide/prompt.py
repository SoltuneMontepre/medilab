"""The system prompt of a turn, as blocks with cache points: the rules, what the assistant can do by area and the
guide's core, the same for every turn of a database; then the person's role guides and the parts of the conversation's
areas."""

from odoo.addons.sol_assistant.constants.guide import CATEGORY_ALWAYS
from odoo.addons.sol_assistant.services.bedrock_client import tool_name
from odoo.addons.sol_assistant.services.guide.index import categories, core, guide_text
from odoo.addons.sol_assistant.services.instructions import GUIDE, RULES, marked
from odoo.addons.sol_assistant.services.operations import declared_operations, installed

CACHE_POINT = {"cache_point": True}
AREAS_INTRO = (
    "MediLab's areas, with the operations of each. You are given the operations and the guide of some of them; call "
    "tools_more with an area to be given the others'. Call guide_read for a part of the guide you were not given, and "
    "help_find for how MediLab works."
)
UNREAD_INTRO = (
    "Areas whose records you cannot look at or change yet: explain them from the guide, and say the person does it on "
    "their screen."
)


def capabilities(env):
    """What the assistant can do in this database, by area, and the areas it cannot look at yet."""
    by_area = {}
    for operation in declared_operations().values():
        if operation.category != CATEGORY_ALWAYS and operation.available_in(env):
            by_area.setdefault(operation.category, []).append(tool_name(operation.name))
    lines = [AREAS_INTRO]
    unread = []
    for category in categories().values():
        if not installed(category["module"])(env):
            continue
        if category["id"] in by_area:
            lines.append(f"- {category['id']}: {category['description']} ({', '.join(by_area[category['id']])})")
        else:
            unread.append(f"- {category['id']}: {category['description']}")
    if unread:
        lines += ["", UNREAD_INTRO, *unread]
    return "\n".join(lines)


def system_blocks(env, selection):
    """The system prompt's blocks: what is the same for the whole database, a cache point, the role guides and the
    areas' parts, and a cache point. The guide is marked as MediLab's data."""
    guide_core, _tokens = core()
    blocks = [{"text": f"{RULES}\n\n{capabilities(env)}\n\n# The guide\n\n{marked(GUIDE, [guide_core])}"}, CACHE_POINT]
    parts = [*selection.role_parts(), *selection.area_parts()]
    if parts:
        blocks += [{"text": marked(GUIDE, [guide_text(part["file"]) for part in parts])}, CACHE_POINT]
    return blocks
