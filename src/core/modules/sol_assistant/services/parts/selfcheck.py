"""The assistant's self-check: whether its operations, reads, how-to catalogue and indexes still match MediLab's
models, views, actions and menus, so that a change to MediLab's code is caught before it breaks the assistant. It
changes nothing. Each finding names the file of the assistant that has to follow the change. An operations file
that names no USES yet is a warning: it is printed and does not fail the check, unlike what no longer matches.

The checks of the module's own files (operation names, summaries and confirmations, USES lists and the indexes) read
only the files, so they also run without Odoo; the others read the models, views, actions and menus of a database."""

import ast
import importlib
import json
import sys
from pathlib import Path

from odoo.addons.sol_assistant.constants.guide import (
    DEFAULT_CATEGORIES,
    GUIDE_FOLDER,
    HELP_FOLDER,
    INDEX_FILE,
    LEFT_OUT_MODULES,
    PROFILES,
)
from odoo.addons.sol_assistant.constants.operations import TIER_READ
from odoo.addons.sol_assistant.constants.screens import (
    HOWTO_FOLDER,
    MENU_ARCHIVE,
    MENU_UNARCHIVE,
    TARGET_ACTION_MENU,
    TARGET_BUTTON,
    TARGET_FIELD,
    TARGET_LINE,
    TARGET_SCREEN,
    TARGET_TAB,
)
from odoo.addons.sol_assistant.constants.situations import ROLE_ANY, SITUATIONS_FOLDER

MODULE = Path(__file__).resolve().parents[2]
PACKAGE = "odoo.addons.sol_assistant"
OPERATIONS_FOLDER = "operations"
READ_SPECS_FILE = "services/read_specs.py"
GUIDE_CONSTANTS_FILE = "constants/guide.py"
DECLARE = "assistant_operation"
USES = "USES"

KIND_IMPORT = "import"
KIND_DUPLICATE = "duplicate"
KIND_DECLARATION = "declaration"
KIND_USES = "uses"
KIND_NO_USES = "no-uses"
KIND_READ = "read"
KIND_HOWTO = "howto"
KIND_INDEX = "index"

# The people a situation involves who work outside the laboratory and have no profile.
OUTSIDE_PARTIES = ("customer", "subcontractor")
# The Actions menu entries every form has, which name no action of their own.
COMMON_MENU_ENTRIES = ("delete", "duplicate", "export", "print")
ACTION_PREFIX = "ir.actions."
# The findings that are printed and do not fail the check.
WARNINGS = (KIND_NO_USES,)


def finding(kind, owner_file, name, problem):
    """One thing of the assistant that no longer matches MediLab.

    Example: finding("uses", "operations/invoices.py", "account.move.sent_at", "account.move has no field or method
    sent_at") gives {"kind": "uses", "owner_file": "operations/invoices.py", "name": "account.move.sent_at",
    "problem": "account.move has no field or method sent_at"}."""
    return {"kind": kind, "owner_file": owner_file, "name": name, "problem": problem}


def run(env):
    """Every finding of the five checks, the files' checks first, in the order of the files; empty when the assistant
    matches the database's modules.

    Example: run(env) gives [] on a database where every operation, read, how-to entry and index entry is found."""
    found, declared = declarations()
    found += indexes()
    # Full rights only to inspect the models, views, actions and menus of the database; nothing is changed.
    inspector = env(su=True)
    found += uses(inspector, declared)
    found += read_specs(inspector)
    found += howto(inspector)
    return found


def line(item):
    """A finding as one line of the assistant:check task.

    Example: line(finding("index", "data/help/index.json", "x.md", "is missing")) gives
    "[index] data/help/index.json: x.md: is missing"."""
    return f"[{item['kind']}] {item['owner_file']}: {item['name']}: {item['problem']}"


def failing(found):
    """The findings that fail the check: all but the warnings.

    Example: failing([finding("no-uses", "operations/orders.py", "orders", "names no USES")]) gives []."""
    return [item for item in found if item["kind"] not in WARNINGS]


def summary(found):
    """The closing line of the check when it found warnings: how many operations files name no USES yet; empty
    without one.

    Example: summary([finding("no-uses", ...)] * 24) gives "24 operations files name no USES yet: a warning, the
    check does not fail on it"."""
    missing = sum(item["kind"] == KIND_NO_USES for item in found)
    if not missing:
        return ""
    return f"{missing} operations files name no {USES} yet: a warning, the check does not fail on it"


def main(env):
    """Print one line per finding and end with a failing exit status when there is any but a warning, for the
    assistant:check task in an Odoo shell.

    Example: main(env) prints "[uses] operations/support.py: medilab.customer.citizen_id: medilab.customer has no
    field or method citizen_id" and exits with 1."""
    found = run(env)
    for item in found:
        sys.stdout.write(f"{line(item)}\n")
    if closing := summary(found):
        sys.stdout.write(f"{closing}\n")
    sys.stdout.flush()
    if failing(found):
        raise SystemExit(1)


# The module's files.


def declarations(root=MODULE):
    """The findings of the operation declarations, read from the operations files without importing them, and the
    files that declare operations: a name declared twice, a changing operation without a summary or a confirmation,
    and a file without USES, as a warning. A name or tier that is worked out when the file runs, such as one in an f-string, is not
    checked here.

    Example: declarations() gives ([], ["operations/accounting.py", ...]) when every declaration is right."""
    found = []
    first = {}
    declaring = []
    resolved = {}
    for path in sorted((root / OPERATIONS_FOLDER).glob("*.py")):
        if path.name == "__init__.py":
            continue
        owner = path.relative_to(root).as_posix()
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=owner)
        names = _strings(root, tree, resolved)
        calls = [node for node in ast.walk(tree) if isinstance(node, ast.Call) and _called(node) == DECLARE]
        if not calls:
            continue
        declaring.append(owner)
        if not any(_binds(node, USES) for node in tree.body):
            found.append(
                finding(KIND_NO_USES, owner, path.stem, f"names no {USES} of the model methods and fields it calls")
            )
        for call in calls:
            name = _value(_argument(call, 0, "name"), names)
            shown = name or f"line {call.lineno}"
            if name:
                if name in first:
                    found.append(finding(KIND_DUPLICATE, owner, name, f"is declared again; {first[name]} declares it"))
                else:
                    first[name] = f"{owner}:{call.lineno}"
            if _value(_argument(call, 3, "tier"), names) == TIER_READ:
                continue
            for part in ("summary", "confirmation"):
                if not _keyword(call, part):
                    found.append(finding(KIND_DECLARATION, owner, shown, f"changes something and has no {part}"))
    return found, declaring


def indexes(root=MODULE):
    """The findings of the guide, help and situation indexes: a file an entry names that is missing, a category or a
    profile named that is not defined, and a how-to file the how-to index names that is missing.

    Example: indexes() gives [finding("index", "data/situations/index.json", "late-sample", "names the category
    lab, which the guide's index does not define")] for a situation of an unknown category."""
    found = []
    guide = _json(root, GUIDE_FOLDER)
    guide_owner = f"{GUIDE_FOLDER}/{INDEX_FILE}"
    categories = {category["id"] for category in guide["categories"]}
    profiles = {profile["id"] for profile in guide["profiles"]}

    def missing_file(owner, folder, name, file):
        if not (root / folder / file).is_file():
            found.append(finding(KIND_INDEX, owner, name, f"names the file {folder}/{file}, which does not exist"))

    def unknown(owner, name, kind, values, known):
        for value in values:
            if value not in known:
                defined = "the guide's index" if kind in ("category", "profile") else "the profiles"
                found.append(
                    finding(KIND_INDEX, owner, name, f"names the {kind} {value}, which {defined} does not define")
                )

    missing_file(guide_owner, GUIDE_FOLDER, "core", guide["core"]["file"])
    for category in guide["categories"]:
        unknown(guide_owner, category["id"], "profile", category.get("default_for", ()), profiles)
    for profile in guide["profiles"]:
        missing_file(guide_owner, GUIDE_FOLDER, profile["id"], profile["role_guide"])
        unknown(guide_owner, profile["id"], "category", profile.get("default_categories", ()), categories)
    for part in guide["parts"]:
        missing_file(guide_owner, GUIDE_FOLDER, part["id"], part["file"])
        unknown(guide_owner, part["id"], "category", [part["category"]] if part.get("category") else [], categories)
        unknown(guide_owner, part["id"], "category", part.get("with_categories", ()), categories)
        unknown(guide_owner, part["id"], "profile", [part["profile"]] if part.get("profile") else [], profiles)
    coded = {profile for profile, _title in PROFILES}
    unknown(guide_owner, "profiles", "profile", sorted(profiles - coded), coded)
    unknown(GUIDE_CONSTANTS_FILE, "PROFILES", "profile", sorted(coded - profiles), profiles)
    unknown(GUIDE_CONSTANTS_FILE, "DEFAULT_CATEGORIES", "category", DEFAULT_CATEGORIES, categories)

    help_owner = f"{HELP_FOLDER}/{INDEX_FILE}"
    for topic in _json(root, HELP_FOLDER)["topics"]:
        missing_file(help_owner, HELP_FOLDER, topic["file"], topic["file"])

    situations_owner = f"{SITUATIONS_FOLDER}/{INDEX_FILE}"
    roles = profiles | {ROLE_ANY, *OUTSIDE_PARTIES}
    for situation in _json(root, SITUATIONS_FOLDER)["situations"]:
        name = situation["id"]
        missing_file(situations_owner, SITUATIONS_FOLDER, name, situation["file"])
        unknown(situations_owner, name, "category", [situation["category"]], categories)
        unknown(situations_owner, name, "role", situation.get("roles", ()), roles)
        for way in situation.get("ways_out", ()):
            unknown(situations_owner, f"{name}/{way['id']}", "role", way.get("roles", ()), roles)

    howto_owner = f"{HOWTO_FOLDER}/{INDEX_FILE}"
    for item in _json(root, HOWTO_FOLDER)["document_types"]:
        missing_file(howto_owner, HOWTO_FOLDER, item["id"], item["file"])
    return found


def _json(root, folder, file=INDEX_FILE):
    return json.loads((root / folder / file).read_text(encoding="utf-8"))


def _called(call):
    function = call.func
    return function.id if isinstance(function, ast.Name) else getattr(function, "attr", None)


def _binds(node, name):
    targets = node.targets if isinstance(node, ast.Assign) else [getattr(node, "target", None)]
    return any(isinstance(target, ast.Name) and target.id == name for target in targets)


def _argument(call, position, keyword):
    if len(call.args) > position:
        return call.args[position]
    return next((item.value for item in call.keywords if item.arg == keyword), None)


def _keyword(call, keyword):
    value = next((item.value for item in call.keywords if item.arg == keyword), None)
    return value is not None and not (isinstance(value, ast.Constant) and value.value is None)


def _value(node, names):
    """The string a name or a tier argument is, when the file says it without running: a text, or a constant of the
    file or of a module of the assistant it imports."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.Name):
        return names.get(node.id)
    return None


def _strings(root, tree, resolved):
    """The names a file binds to a text at its top level, its own and those it imports from the assistant's modules."""
    names = {}
    for node in tree.body:
        if isinstance(node, ast.ImportFrom) and (node.module or "").startswith(f"{PACKAGE}."):
            imported = _module_strings(root, node.module, resolved)
            for alias in node.names:
                if alias.name in imported:
                    names[alias.asname or alias.name] = imported[alias.name]
        elif (
            isinstance(node, ast.Assign) and isinstance(node.value, ast.Constant) and isinstance(node.value.value, str)
        ):
            for target in node.targets:
                if isinstance(target, ast.Name):
                    names[target.id] = node.value.value
    return names


def _module_strings(root, module, resolved):
    if module not in resolved:
        resolved[module] = {}
        path = root.joinpath(*module.removeprefix(f"{PACKAGE}.").split(".")).with_suffix(".py")
        if path.is_file():
            resolved[module] = _strings(root, ast.parse(path.read_text(encoding="utf-8")), resolved)
    return resolved[module]


# The database's models, views, actions and menus.


def uses(env, declaring):
    """The findings of the operations files' USES: a file that does not import, a USES entry that is not a pair of a
    model and a name, and a model, field or method it names that the database does not have.

    Example: uses(env, ["operations/invoices.py"]) gives [] when account.move has every field and method the file
    names."""
    found = []
    for owner in declaring:
        module_name = f"{PACKAGE}.{owner.removesuffix('.py').replace('/', '.')}"
        try:
            module = importlib.import_module(module_name)
        except Exception as error:
            kind = KIND_DUPLICATE if "declared twice" in str(error) else KIND_IMPORT
            found.append(finding(kind, owner, module_name, f"does not import: {type(error).__name__}: {error}"))
            continue
        for entry in getattr(module, USES, None) or ():
            if not (isinstance(entry, tuple) and len(entry) == 2 and all(isinstance(part, str) for part in entry)):
                found.append(finding(KIND_USES, owner, repr(entry), "is not a pair of a model and a field or method"))
                continue
            model, path = entry
            problem = _path_problem(env, model, path, methods=True)
            if problem:
                found.append(finding(KIND_USES, owner, f"{model}.{path}", problem))
    return found


def read_specs(env):
    """The findings of the document types the assistant lists and reads: a model that does not exist, and a field of
    its lists, reads, filters, order, related filters, withheld or searched fields that the model does not have. A
    type of a module that is not installed is not checked.

    Example: read_specs(env) gives [finding("read", "services/read_specs.py", "customer.vat", "medilab.customer has
    no field vat")] after the field is renamed."""
    from odoo.addons.sol_assistant.services.read_specs import DOCUMENT_TYPES

    found = []
    modules = set(env.registry._init_modules)
    for spec in DOCUMENT_TYPES:
        if spec.module not in modules:
            continue
        if spec.model not in env.registry:
            found.append(
                finding(KIND_READ, READ_SPECS_FILE, spec.name, f"reads the model {spec.model}, which does not exist")
            )
            continue
        named = [*spec.list_fields, *spec.read_fields, *spec.withheld, *spec.searched]
        named += [value for value in (spec.status, spec.date, spec.department) if value]
        named += [spec.mine[0]] if spec.mine else []
        named += [field for _argument_name, field, _meaning in spec.related]
        named += [part.split()[0] for part in (spec.order or "").split(",") if part.strip()]
        for path in dict.fromkeys(named):
            problem = _path_problem(env, spec.model, path)
            if problem:
                found.append(finding(KIND_READ, READ_SPECS_FILE, f"{spec.name}.{path}", problem))
    return found


def howto(env):
    """The findings of the how-to catalogue of the installed modules: a model that does not exist, and a field,
    button, tab, line, action, menu entry or board button of an entry, its states' targets or its board screen that is
    not on the model's forms or among the actions and menus.

    Example: howto(env) gives [finding("howto", "data/howto/invoice.json", "invoice.send", "account.move has no
    button action_send_invoice on its forms")] after the button is removed."""
    found = []
    modules = set(env.registry._init_modules).difference(LEFT_OUT_MODULES)
    for item in _json(MODULE, HOWTO_FOLDER)["document_types"]:
        owner = f"{HOWTO_FOLDER}/{item['file']}"
        if item["module"] not in modules or not (MODULE / owner).is_file():
            continue
        catalogue = _json(MODULE, HOWTO_FOLDER, item["file"])
        model = item["model"]
        screen = catalogue.get("screen")
        if (model is not None or not screen) and model not in env.registry:
            found.append(finding(KIND_HOWTO, owner, item["id"], f"is about the model {model}, which does not exist"))
            continue
        forms = _forms(env, model) if model is not None else {}
        if screen:
            for problem in _screen_problems(env, screen):
                found.append(finding(KIND_HOWTO, owner, item["id"], problem))
        for entry in catalogue["entries"]:
            module = entry.get("module", catalogue["module"])
            if module not in modules:
                continue
            targets = [
                entry["target"],
                *(state["target"] for state in entry.get("by_state") or () if state.get("target")),
            ]
            for target in targets:
                if model is None and screen:
                    target = {**target, "kind": TARGET_SCREEN, "action": target.get("action") or screen.get("action")}
                problem = _target_problem(env, model, forms, target, module)
                if problem:
                    found.append(finding(KIND_HOWTO, owner, entry["id"], problem))
    return found


def _path_problem(env, model, path, methods=False):
    """What is missing for a field, a dotted path of relational fields, or with `methods` a method at its end, on the
    model; None when it is there."""
    if model not in env.registry:
        return f"the model {model} does not exist"
    *relations, last = path.split(".")
    current = model
    for name in relations:
        field = env[current]._fields.get(name)
        if field is None or not field.relational:
            return f"{current} has no relational field {name}"
        current = field.comodel_name
    if last in env[current]._fields:
        return None
    if methods and callable(getattr(type(env[current]), last, None)):
        return None
    return f"{current} has no {'field or method' if methods else 'field'} {last}"


def _forms(env, model):
    """The field, button and tab names of every form of the model, with what inherits from it."""
    names = {"fields": set(), "buttons": set(), "tabs": set()}
    line_buttons: dict[str, set[str]] = {}
    for view in env["ir.ui.view"].search([("model", "=", model), ("type", "=", "form"), ("mode", "=", "primary")]):
        arch = view._get_combined_arch()
        names["fields"].update(arch.xpath("//field/@name"))
        names["buttons"].update(arch.xpath("//button/@name"))
        names["tabs"].update(arch.xpath("//page/@name"), arch.xpath("//page/@string"))
        for lines in arch.xpath("//field/list"):
            field = lines.getparent().get("name")
            if field:
                line_buttons.setdefault(field, set()).update(lines.xpath("button[@type='object']/@name"))
    return {**names, "line_buttons": line_buttons}


def _action(env, xml_id, module):
    """The action an external id names, with the module of the catalogue when it names none; None when it is not an
    action."""
    if not xml_id:
        return None
    record = env.ref(xml_id if "." in xml_id else f"{module}.{xml_id}", raise_if_not_found=False)
    return record if record is not None and record._name.startswith(ACTION_PREFIX) else None


def _action_in(name):
    """The external id inside a button name written as %(module.action)d, or None."""
    return name[2:-2] if name.startswith("%(") and name.endswith(")d") else None


def _target_problem(env, model, forms, target, module):
    kind = target.get("kind")
    name = target.get("name", "")
    if kind == TARGET_SCREEN:
        if not _action(env, target.get("action", ""), module):
            return f"opens the action {target.get('action')}, which does not exist"
        inner = _action_in(name)
        if inner and not _action(env, inner, module):
            return f"names the action {inner}, which does not exist"
        return None
    if kind == TARGET_FIELD:
        if name not in env[model]._fields:
            return f"{model} has no field {name}"
        return None if name in forms["fields"] else f"the field {name} is on no form of {model}"
    if kind == TARGET_BUTTON:
        inner = _action_in(name)
        if inner:
            action = _action(env, inner, module)
            if action is None:
                return f"names the action {inner}, which does not exist"
            return None if str(action.id) in forms["buttons"] else f"the button of {inner} is on no form of {model}"
        if not callable(getattr(type(env[model]), name, None)):
            return f"{model} has no method {name}"
        return None if name in forms["buttons"] else f"the button {name} is on no form of {model}"
    if kind == TARGET_TAB:
        return None if name in forms["tabs"] else f"the tab {name} is on no form of {model}"
    if kind == TARGET_LINE:
        field = env[model]._fields.get(target.get("field", ""))
        if field is None or field.type not in ("one2many", "many2many"):
            return f"{model} has no lines field {target.get('field')}"
        if name in forms["line_buttons"].get(field.name, ()):
            return _path_problem(env, field.comodel_name, name, methods=True)
        return _path_problem(env, field.comodel_name, name)
    if kind == TARGET_ACTION_MENU:
        if name in (MENU_ARCHIVE, MENU_UNARCHIVE):
            return None if "active" in env[model]._fields else f"{model} has no active field to archive by"
        if name in COMMON_MENU_ENTRIES or _action(env, name, module):
            return None
        return f"names the action {name}, which does not exist"
    return None


def _screen_problems(env, screen):
    """What is missing of a board's screen: its action, the menu path that opens it and what its buttons run."""
    problems = []
    action = _action(env, screen.get("action", ""), "")
    if action is None:
        return [f"opens the board's action {screen.get('action')}, which does not exist"]
    path = screen.get("menu") or []
    if path and path not in _menu_paths(env, action):
        problems.append(f"no menu {' › '.join(path)} opens the action {screen['action']}")
    for button in (screen.get("layout") or {}).get("buttons", ()):
        runs = button.get("runs", "")
        if "." not in runs:
            continue
        first = runs.split(".", 1)[0]
        if first in env.registry._init_modules:
            if _action(env, runs, "") is None:
                problems.append(f"the button {button['name']} opens the action {runs}, which does not exist")
            continue
        model, method = runs.rsplit(".", 1)
        problem = _path_problem(env, model, method, methods=True)
        if problem:
            problems.append(f"the button {button['name']} runs {runs}: {problem}")
    return problems


def _menu_paths(env, action):
    """The paths of menu names, in English, from the top, of every menu that opens the action."""
    menus = env["ir.ui.menu"].with_context(lang="en_US")
    paths = []
    for menu in menus.search([("action", "=", f"{action._name},{action.id}")]):
        chain = []
        while menu:
            chain.insert(0, menu.name)
            menu = menu.parent_id
        paths.append(chain)
    return paths
