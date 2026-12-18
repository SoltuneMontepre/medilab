"""Where things are on MediLab's screens, read from the live views as the person asking: the action and the menu that
open a document type, the tabs, fields and buttons of its form, and the steps that reach one of them. It only reads,
calls no model method and runs as the person, so what their groups hide on the screen is hidden here too."""

import re

from dateutil.relativedelta import relativedelta
from lxml import etree

from odoo import fields
from odoo.exceptions import AccessError
from odoo.tools.safe_eval import datetime, safe_eval, time

from odoo.addons.sol_assistant.constants.screens import (
    ALWAYS,
    CHATTER_ACTIVITY,
    CHATTER_ATTACHMENT,
    CHATTER_FOLLOWERS,
    CHATTER_MESSAGE,
    CHATTER_NOTE,
    FILE_WIDGETS,
    HISTORY_BUTTON,
    MENU_ARCHIVE,
    MENU_DELETE,
    MENU_DUPLICATE,
    MENU_EXPORT,
    MENU_PRINT,
    MENU_SEPARATOR,
    MENU_UNARCHIVE,
    NEVER,
    REASON_HIDDEN,
    REASON_NO_SCREEN,
    REASON_NOT_NOW,
    REASON_READ_ONLY,
    REASON_UNKNOWN,
    STEP_ACTION_MENU,
    STEP_BUTTON,
    STEP_CHATTER,
    STEP_CONFIRM,
    STEP_FIELD,
    STEP_LINE,
    STEP_MENU,
    STEP_NEW,
    STEP_OPEN,
    STEP_PORTAL,
    STEP_SAVE,
    STEP_SELECT,
    STEP_TAB,
    TARGET_ACTION_MENU,
    TARGET_BUTTON,
    TARGET_CHATTER,
    TARGET_CREATE,
    TARGET_FIELD,
    TARGET_HISTORY,
    TARGET_LINE,
    TARGET_LIST,
    TARGET_PORTAL,
    TARGET_SCREEN,
    TARGET_TAB,
)
from odoo.addons.sol_laboratory.services.document_code import document_code

WINDOW_ACTION = "ir.actions.act_window"
# The parsed forms of each database, with the registry they were read in, by model, view, language and architecture. A
# registry is not hashable; a module upgrade builds a new one, which starts the database's forms again.
_FORMS = {}
_NAMES = re.compile(r"[A-Za-z_]\w*")
_ACTION_NAME = re.compile(r"%\((.+)\)d")


def screen_of(env, model):
    """The window action that opens the document type's list and form for the person, with its menu path in their
    language, or None when no menu of theirs opens it. The first is the action of the shortest menu path without a
    domain; `others` are the other actions of the document type the person sees, such as My tasks."""
    found = [(action, menus) for action in _window_actions(env, model) if (menus := _menu_paths(env, action))]
    if not found:
        return None
    found.sort(key=lambda item: (_has_domain(item[0]), len(item[1][0]), item[0].id))
    screens = [_screen(action, menus) for action, menus in found]
    return {
        "model": model,
        "type": _type_name(env, model),
        **screens[0],
        "others": screens[1:],
    }


def action_screen(env, xml_id):
    """The screen a window or client action opens for the person, such as a board, with its menu path in their
    language, or None when no menu of theirs opens it."""
    # sudo: an action's definition, which the web client reads for whoever opens its menu.
    action = env.ref(xml_id, raise_if_not_found=False)
    if action is None or not action._name.startswith("ir.actions."):
        return None
    menus = _menu_paths(env, action.sudo())
    return _screen(action.sudo(), menus) if menus else None


def layout_of(env, model, record=None):
    """The form of the document type as the person sees it: its tabs in order, its fields with the tab each is on,
    its header, button box and sheet buttons with what each runs, its status bar and whether it has a chatter. Given a
    record, each place says whether it shows now and each field whether the person may change it now; without one,
    a place shown or editable only under a condition says None. Labels are in the person's language."""
    if not env[model].has_access("read"):
        return None
    screen = screen_of(env, model)
    view = env[model].get_view(_form_view(env, screen), "form")
    form = _parsed(env, model, view)
    values = _values(record, form["names"]) if record else None
    writable = _writable(env, model, record)

    def check(expression, default=False):
        return _evaluate(expression, values, record, default)

    tabs = {tab["key"]: tab for tab in form["tabs"]}

    def tab_shows(key):
        return True if key is None else _negated(check(tabs[key]["invisible"]))

    layout = {
        "model": model,
        "type": _type_name(env, model),
        "action": screen["action"] if screen else "",
        "path": screen["path"] if screen else "",
        "url": _record_url(screen, record),
        "record": record.id if record else None,
        "status": _status(form["status"], record),
        "tabs": [
            {"name": tab["key"], "label": tab["label"], "shows": _negated(check(tab["invisible"]))}
            for tab in form["tabs"]
        ],
        "fields": [],
        "buttons": [],
        "chatter": form["chatter"],
        "attachments": form["chatter"] and "message_attachment_count" in env[model]._fields,
        "files": [field["name"] for field in form["fields"] if field["widget"] in FILE_WIDGETS],
    }
    for field in form["fields"]:
        shows = _both(tab_shows(field["tab"]), _negated(check(field["invisible"])))
        read_only = check(field["readonly"], field["read_only"])
        layout["fields"].append(
            {
                "name": field["name"],
                "label": field["label"],
                "type": field["type"],
                "widget": field["widget"],
                "tab": field["tab"],
                "shows": shows,
                "editable": _both(writable, _negated(read_only)) if shows is not False else False,
                "required": check(field["required"], field["needed"]),
                **({"line_buttons": field["line_buttons"]} if field["line_buttons"] else {}),
            }
        )
    for button in form["buttons"]:
        layout["buttons"].append(
            {
                "name": button["name"],
                "label": button["label"],
                "type": button["type"],
                "area": button["area"],
                "tab": button["tab"],
                "runs": button["runs"],
                "confirm": button["confirm"],
                "shows": _both(tab_shows(button["tab"]), _negated(check(button["invisible"]))),
            }
        )
    return layout


def locate(env, model, target, record=None, subject=""):
    """The steps that take the person to a place of the document type's screens, each a short label in their language
    with its kind and the technical name the web side brings into view, and what the web client needs to open it.
    `target` is a field, button or tab name, or an object with its `kind` and `name` as the how-to catalogue writes
    it. `subject` names the document type in plain words, such as "payment", for the step that opens a record without
    a code. `reachable` is False with a `reason` when the person cannot get there now; the steps still say where it is.

    Example: locate(env, "account.payment", {"kind": "chatter", "name": "attachment"}, payment, "payment") gives the
    steps Open Accounting > Payments, Open the payment and Click Attach files."""
    if isinstance(target, str):
        target = {"name": target}
    screen = screen_of(env, model)
    if screen is None:
        return _located([], screen, record, reason=REASON_NO_SCREEN)
    kind = target.get("kind")
    steps = [_menu_step(env, screen)]
    if kind == TARGET_LIST:
        return _located(steps, screen, record)
    if kind == TARGET_CREATE:
        steps.append(_step(STEP_NEW, env._("Click New"), "new"))
        return _located(steps, screen, None, new=True)
    if kind == TARGET_SCREEN:
        return locate_screen(env, target.get("action", ""), target.get("name", ""))
    if kind == TARGET_PORTAL:
        return _located(
            [_step(STEP_PORTAL, env._("Open %s in the portal", target["path"]), target["path"])], None, None
        )
    if kind == TARGET_ACTION_MENU and target.get("name") == MENU_EXPORT:
        steps += [
            _step(STEP_SELECT, env._("Select the records in the list"), "select"),
            _step(STEP_ACTION_MENU, env._("Click Actions"), "actions"),
            _step(STEP_ACTION_MENU, env._("Choose %s", env._("Export")), MENU_EXPORT),
        ]
        return _located(steps, screen, None, reason="" if env[model].has_access("read") else REASON_HIDDEN)

    steps.append(_open_step(env, model, record, subject))
    layout = layout_of(env, model, record)
    if layout is None:
        return _located(steps, screen, record, reason=REASON_HIDDEN)
    if kind == TARGET_ACTION_MENU:
        return _in_action_menu(env, model, target.get("name", ""), record, layout, screen, steps)
    if kind == TARGET_CHATTER:
        return _in_chatter(env, target.get("name", ""), record, layout, screen, steps)
    if kind == TARGET_HISTORY:
        target = {"kind": TARGET_BUTTON, "name": HISTORY_BUTTON}
    if kind == TARGET_LINE:
        return _on_line(env, model, target, record, layout, screen, steps)

    name = target.get("name", "")
    field = next((field for field in layout["fields"] if field["name"] == name), None)
    button = next((button for button in layout["buttons"] if _is_button(button, name)), None)
    tab = next((tab for tab in layout["tabs"] if name in (tab["name"], tab["label"])), None)
    if kind in (TARGET_FIELD, None) and field:
        return _to_field(env, field, record, layout, screen, steps)
    if kind in (TARGET_BUTTON, TARGET_HISTORY, None) and button:
        return _to_button(env, button, record, layout, screen, steps)
    if kind in (TARGET_TAB, None) and tab:
        steps.append(_step(STEP_TAB, env._("Go to the %s tab", tab["label"]), tab["name"]))
        return _located(steps, screen, record, tab=tab["name"], reason=_shown(tab["shows"]))
    known = kind == TARGET_FIELD and name in env[model]._fields
    return _located(steps, screen, record, reason=REASON_HIDDEN if known else REASON_UNKNOWN)


def locate_screen(env, xml_id, place=""):
    """The steps that open another screen, such as a board, and the place on it the how-to catalogue names."""
    screen = action_screen(env, xml_id)
    if screen is None:
        return _located([], None, None, reason=REASON_NO_SCREEN)
    steps = [_menu_step(env, screen)]
    return _located(steps, screen, None, place=place)


def _to_field(env, field, record, layout, screen, steps):
    if field["tab"]:
        steps.append(_tab_step(env, layout, field["tab"]))
    steps.append(_step(STEP_FIELD, _field_label(env, field), field["name"]))
    steps.append(_step(STEP_SAVE, env._("Save"), "save"))
    reason = _shown(field["shows"]) or (REASON_READ_ONLY if field["editable"] is False else "")
    return _located(steps, screen, record, tab=field["tab"], field=field["name"], reason=reason)


def _to_button(env, button, record, layout, screen, steps):
    if button["tab"]:
        steps.append(_tab_step(env, layout, button["tab"]))
    steps.append(_step(STEP_BUTTON, env._("Click %s", button["label"]), button["name"]))
    if button["confirm"]:
        steps.append(_step(STEP_CONFIRM, env._("Confirm in the dialog"), "confirm"))
    return _located(steps, screen, record, tab=button["tab"], button=button["name"], reason=_shown(button["shows"]))


def _on_line(env, model, target, record, layout, screen, steps):
    field = next((field for field in layout["fields"] if field["name"] == target.get("field")), None)
    if field is None:
        return _located(steps, screen, record, reason=REASON_HIDDEN)
    if field["tab"]:
        steps.append(_tab_step(env, layout, field["tab"]))
    name = target.get("name", "")
    line_button = next((button for button in field.get("line_buttons", ()) if button["name"] == name), None)
    if line_button:
        steps.append(_step(STEP_BUTTON, env._("Click %s", line_button["label"]), name))
        if line_button["confirm"]:
            steps.append(_step(STEP_CONFIRM, env._("Confirm in the dialog"), "confirm"))
        return _located(steps, screen, record, tab=field["tab"], field=field["name"], reason=_shown(field["shows"]))
    comodel = env[model]._fields[field["name"]].comodel_name
    line_field = env[comodel]._fields.get(name) if comodel else None
    if name and line_field is None:
        return _located(steps, screen, record, tab=field["tab"], field=field["name"], reason=REASON_HIDDEN)
    steps.append(_step(STEP_LINE, env._("Click Add a line in %s", field["label"]), field["name"]))
    if line_field:
        label = line_field._description_string(env)
        steps.append(_step(STEP_FIELD, env._("Fill in %s", label), line_field.name))
    steps.append(_step(STEP_SAVE, env._("Save"), "save"))
    reason = _shown(field["shows"]) or (REASON_READ_ONLY if field["editable"] is False else "")
    return _located(steps, screen, record, tab=field["tab"], field=field["name"], reason=reason)


def _in_action_menu(env, model, name, record, layout, screen, steps):
    steps.append(_step(STEP_ACTION_MENU, env._("Click the gear icon (Actions)"), "actions"))
    allowed = {
        MENU_DELETE: ("unlink", env._("Delete")),
        MENU_ARCHIVE: ("write", env._("Archive")),
        MENU_UNARCHIVE: ("write", env._("Unarchive")),
        MENU_DUPLICATE: ("create", env._("Duplicate")),
    }
    if name in allowed:
        access, label = allowed[name]
        steps.append(_step(STEP_ACTION_MENU, env._("Choose %s", label), name))
        archivable = name not in (MENU_ARCHIVE, MENU_UNARCHIVE) or "active" in env[model]._fields
        reason = "" if archivable and _allowed(env, model, record, access) else REASON_HIDDEN
        return _located(steps, screen, record, reason=reason)
    reports = _bound_actions(env, model, name)
    if not reports:
        return _located(steps, screen, record, reason=REASON_HIDDEN if name == MENU_PRINT else REASON_UNKNOWN)
    action = reports[0]
    if action._name == "ir.actions.report":
        steps.append(_step(STEP_ACTION_MENU, env._("Choose Print, then %s", action.name), _xml_id(action)))
    else:
        steps.append(_step(STEP_ACTION_MENU, env._("Choose %s", action.name), _xml_id(action)))
    return _located(steps, screen, record)


def _in_chatter(env, name, record, layout, screen, steps):
    labels = {
        CHATTER_MESSAGE: env._("Send message"),
        CHATTER_NOTE: env._("Log note"),
        CHATTER_ACTIVITY: env._("Activity"),
        CHATTER_ATTACHMENT: env._("Attach files"),
        CHATTER_FOLLOWERS: env._("Followers"),
    }
    if name not in labels:
        return _located(steps, screen, record, reason=REASON_UNKNOWN)
    steps.append(_step(STEP_CHATTER, env._("Click %s", labels[name]), name))
    reason = "" if layout["chatter"] and (name != CHATTER_ATTACHMENT or layout["attachments"]) else REASON_HIDDEN
    return _located(steps, screen, record, reason=reason)


def _located(steps, screen, record, reason="", new=False, tab=None, field=None, button=None, place=""):
    """The steps and what the web client needs to open the place: the action, its address, the record, and the tab,
    field, button or place of a board to bring into view."""
    url = ""
    if screen:
        url = f"{screen['url']}/new" if new else _record_url(screen, record)
    return {
        "reachable": not reason,
        "reason": reason,
        "steps": steps,
        "focus": {
            "action": screen["action"] if screen else "",
            "url": url,
            "model": screen.get("model", "") if screen else "",
            "record": record.id if record else None,
            "tab": tab,
            "field": field,
            "button": button,
            "place": place,
        },
    }


def _step(kind, label, name):
    return {"kind": kind, "label": label, "name": name}


def _menu_step(env, screen):
    return _step(STEP_MENU, env._("Open %s", MENU_SEPARATOR.join(screen["menu"])), screen["action"])


def _open_step(env, model, record, subject):
    """The record by its code, or by its document type in plain words, never by its display name."""
    noun = subject or _type_name(env, model)
    if record:
        code = document_code(record)
        label = env._("Open %s", code) if code else env._("Open the %s", noun)
        return _step(STEP_OPEN, label, str(record.id))
    return _step(STEP_OPEN, env._("Open the %s you mean", noun), "")


def _tab_step(env, layout, key):
    label = next((tab["label"] for tab in layout["tabs"] if tab["name"] == key), key)
    return _step(STEP_TAB, env._("Go to the %s tab", label), key)


def _field_label(env, field):
    label = field["label"]
    if field["widget"] in FILE_WIDGETS:
        return env._("Upload a file in %s", label)
    if field["type"] == "boolean":
        return env._("Tick %s", label)
    if field["type"] in ("selection", "many2one", "many2many"):
        return env._("Choose %s", label)
    if field["type"] == "one2many":
        return env._("Click Add a line in %s", label)
    return env._("Fill in %s", label)


def _shown(shows):
    return REASON_NOT_NOW if shows is False else ""


def _window_actions(env, model):
    # sudo: the definitions of the actions, which the web client reads for whoever opens their menus.
    return env[WINDOW_ACTION].sudo().search([("res_model", "=", model)], order="id")


def _menu_paths(env, action):
    """The menu paths that open the action and that the person sees, shortest first, each a list of the names of its
    menus in their language."""
    # The menus are searched as the person, which leaves out those their groups and access hide. A menu shows only
    # when every menu above it shows too: Odoo counts a menu visible under an app hidden from everyone, such as
    # Invoicing, which the web client never reaches.
    menus = env["ir.ui.menu"].search([("action", "=", f"{action._name},{action.id}")])
    visible = env["ir.ui.menu"]._visible_menu_ids()
    paths = []
    for menu in menus:
        chain = []
        while menu:
            chain.insert(0, menu)
            menu = menu.parent_id
        if all(item.id in visible for item in chain):
            paths.append([item.name for item in chain])
    return sorted(paths, key=len)


def _screen(action, menus):
    xml_id = _xml_id(action)
    path = action.path if "path" in action._fields else ""
    return {
        "action": xml_id,
        "name": action.name,
        "path": path or "",
        "url": f"/odoo/{path or f'action-{xml_id or action.id}'}",
        "menu": menus[0],
        "menus": menus,
    }


def _xml_id(record):
    # sudo: the external id of an action or a report, which its menu already names.
    return record.sudo().get_external_id().get(record.id, "")


def _has_domain(action):
    return bool(action.domain and action.domain.strip() not in ("[]", "False"))


def _type_name(env, model):
    # sudo: the name of the document type, which every internal user sees on the screen.
    return env["ir.model"].sudo()._get(model).name or env[model]._description


def _record_url(screen, record):
    if not screen:
        return ""
    return f"{screen['url']}/{record.id}" if record else screen["url"]


def _form_view(env, screen):
    """The form view the screen's action opens, or None for the document type's default form."""
    if not screen:
        return None
    action = env.ref(screen["action"], raise_if_not_found=False) if screen["action"] else None
    if action is None:
        return None
    action = action.sudo()
    form = action.view_ids.filtered(lambda view: view.view_mode == "form")[:1].view_id
    if not form and action.view_id.type == "form":
        form = action.view_id
    return form.id or None


def _bound_actions(env, model, name):
    """The reports, or the report or server action of an external id, that the gear menu of the document type shows
    to the person."""
    if name and name != MENU_PRINT:
        action = env.ref(name, raise_if_not_found=False)
        found = action.sudo() if action and action._name in ("ir.actions.report", "ir.actions.server") else None
        candidates = found or env["ir.actions.report"].browse()
    else:
        # sudo: the reports bound to the document type, which its gear menu lists for whoever may print them.
        candidates = env["ir.actions.report"].sudo().search([("binding_model_id.model", "=", model)])
    groups = set(env.user._get_group_ids())
    return [action for action in candidates if not action.group_ids or set(action.group_ids.ids) & groups]


def _allowed(env, model, record, access):
    if record:
        try:
            record.check_access(access)
        except AccessError:
            return False
        return True
    return env[model].has_access(access)


def _writable(env, model, record):
    return _allowed(env, model, record, "write")


def _parsed(env, model, view):
    """The tabs, fields, buttons, status bar and chatter of a form's architecture, with their conditions as written,
    kept per model, view, language and architecture, which differs between groups."""
    registry, cache = _FORMS.get(env.registry.db_name, (None, None))
    if registry is not env.registry:
        cache = {}
        _FORMS[env.registry.db_name] = (env.registry, cache)
    key = (model, view["id"], env.lang, hash(view["arch"]))
    if key not in cache:
        cache[key] = _parse(env, model, view["arch"])
    return cache[key]


def _parse(env, model, arch):
    root = etree.fromstring(arch)
    described = env[model].fields_get(attributes=["string", "type", "readonly", "required", "selection"])
    labels = {
        node.get("for"): node.get("string") for node in root.iter("label") if node.get("for") and node.get("string")
    }
    form = {"tabs": [], "fields": [], "buttons": [], "status": None, "chatter": False, "names": set()}
    seen = set()

    def remember(*expressions):
        for expression in expressions:
            form["names"].update(_NAMES.findall(expression or ""))

    def walk(node, tab, area):
        for child in node:
            if not isinstance(child.tag, str):
                continue
            if child.tag == "chatter" or "oe_chatter" in (child.get("class") or ""):
                form["chatter"] = True
            elif child.tag == "page":
                if child.get("invisible") in ALWAYS:
                    continue
                key = child.get("name") or child.get("string") or ""
                form["tabs"].append(
                    {"key": key, "label": child.get("string") or "", "invisible": child.get("invisible")}
                )
                remember(child.get("invisible"))
                walk(child, key, area)
            elif child.tag == "field":
                field(child, tab, area)
            elif child.tag == "button":
                button(child, tab, area)
            elif child.tag == "header":
                walk(child, tab, "header")
            elif child.get("name") == "button_box":
                walk(child, tab, "button_box")
            else:
                walk(child, tab, area)

    def field(node, tab, area):
        name = node.get("name")
        description = described.get(name)
        if description is None or node.get("invisible") in ALWAYS:
            return
        if node.get("widget") == "statusbar" and form["status"] is None:
            visible = [value for value in (node.get("statusbar_visible") or "").split(",") if value]
            states = [
                {"value": value, "label": label}
                for value, label in description.get("selection") or []
                if not visible or value in visible
            ]
            form["status"] = {"field": name, "label": description["string"], "states": states}
            return
        if name in seen:
            return
        seen.add(name)
        remember(node.get("invisible"), node.get("readonly"), node.get("required"))
        form["fields"].append(
            {
                "name": name,
                "label": node.get("string") or labels.get(name) or description["string"],
                "type": description["type"],
                "widget": node.get("widget") or "",
                "tab": tab,
                "area": area,
                "invisible": node.get("invisible"),
                "readonly": node.get("readonly"),
                "required": node.get("required"),
                "read_only": bool(description.get("readonly")),
                "needed": bool(description.get("required")),
                "line_buttons": [
                    {
                        "name": button.get("name"),
                        "label": _button_label(button, {}),
                        "confirm": bool(button.get("confirm")),
                    }
                    for button in node.xpath("./list/button[@type='object'][@name]")
                    if button.get("invisible") not in ALWAYS and button.get("column_invisible") not in ALWAYS
                ],
            }
        )

    def button(node, tab, area):
        if node.get("invisible") in ALWAYS or not node.get("name"):
            return
        remember(node.get("invisible"))
        form["buttons"].append(
            {
                "name": node.get("name"),
                "label": _button_label(node, described),
                "type": node.get("type") or "",
                "area": area,
                "tab": tab,
                "runs": _runs(env, model, node),
                "confirm": bool(node.get("confirm")),
                "invisible": node.get("invisible"),
            }
        )

    walk(root, None, "sheet")
    form["names"] &= set(env[model]._fields)
    return form


def _button_label(node, described):
    """A button's label: its string, its text, or for a stat button the label of the field it shows."""
    label = node.get("string") or " ".join(" ".join(node.itertext()).split())
    if label:
        return label
    inner = node.find(".//field")
    if inner is not None and inner.get("name") in described:
        return inner.get("string") or described[inner.get("name")]["string"]
    return node.get("title") or node.get("aria-label") or node.get("name")


def _is_button(button, name):
    """Whether a name the how-to catalogue writes is the button: its method, or the action it opens as
    %(module.action)d, which the stored view holds as the action's id. The module may be left out."""
    if button["name"] == name:
        return True
    action = _ACTION_NAME.fullmatch(name)
    return bool(action) and (button["runs"] == action[1] or button["runs"].endswith(f".{action[1]}"))


def _runs(env, model, node):
    """What a button runs: the model's method, or the external id of the action it opens."""
    name = node.get("name")
    if node.get("type") != "action":
        return f"{model}.{name}"
    action_id = name.strip("%()d")
    if action_id.isdigit():
        # sudo: the definition of the action a button opens, which the web client reads for whoever clicks it.
        action = env["ir.actions.actions"].sudo().browse(int(action_id)).exists()
        return _xml_id(action) if action else name
    return action_id


def _status(status, record):
    if status is None:
        return None
    return {**status, "value": record[status["field"]] if record else None}


def _values(record, names):
    """The record's values of the fields the form's conditions name, as the web client evaluates them."""
    values = {"id": record.id}
    for name in names:
        field = record._fields[name]
        try:
            value = record[name]
        except AccessError:
            continue
        if field.type == "many2one":
            value = value.id or False
        elif field.type in ("one2many", "many2many"):
            value = value.ids
        elif field.type == "date":
            value = fields.Date.to_string(value) if value else False
        elif field.type == "datetime":
            value = fields.Datetime.to_string(value) if value else False
        values[name] = value
    return values


def _evaluate(expression, values, record, default=False):
    """Whether a condition of the view holds for the record: True or False, or None when it depends on a record that
    was not given or cannot be read as the person."""
    if not expression:
        return default
    if expression in NEVER:
        return False
    if expression in ALWAYS:
        return True
    if values is None:
        return None
    context = {
        **values,
        "uid": record.env.uid,
        "context": dict(record.env.context),
        "parent": {},
        "current_company_id": record.env.company.id,
        "allowed_company_ids": record.env.companies.ids,
        "context_today": lambda: fields.Date.context_today(record),
        "datetime": datetime,
        "relativedelta": relativedelta,
        "time": time,
    }
    try:
        return bool(safe_eval(expression, context))
    except Exception:  # ruff: ignore[blind-except]
        return None


def _negated(value):
    return None if value is None else not value


def _both(first, second):
    """Both of two answers that may be unknown: False when either is False, None when either is unknown."""
    if first is False or second is False:
        return False
    if first is None or second is None:
        return None
    return True
