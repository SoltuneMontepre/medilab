"""Where things are on MediLab's screens: the places a step names and why a place cannot be reached."""

# The folder of the how-to catalogue, in the module, with its index.
HOWTO_FOLDER = "data/howto"

# What a target names: a field, a button, a tab, a line of a list, an item of the gear menu, a part of the chatter, a new
# record, the list, the record's history, or another screen.
TARGET_FIELD = "field"
TARGET_BUTTON = "button"
TARGET_TAB = "tab"
TARGET_LINE = "line"
TARGET_ACTION_MENU = "action_menu"
TARGET_CHATTER = "chatter"
TARGET_CREATE = "create"
TARGET_LIST = "list"
TARGET_HISTORY = "history"
TARGET_SCREEN = "screen"
TARGET_PORTAL = "portal"

# The items of the gear menu that Odoo offers on a form or a list.
MENU_PRINT = "print"
MENU_DELETE = "delete"
MENU_ARCHIVE = "archive"
MENU_UNARCHIVE = "unarchive"
MENU_DUPLICATE = "duplicate"
MENU_EXPORT = "export"

# The parts of the chatter.
CHATTER_MESSAGE = "message"
CHATTER_NOTE = "note"
CHATTER_ACTIVITY = "activity"
CHATTER_ATTACHMENT = "attachment"
CHATTER_FOLLOWERS = "followers"

# The button the audit mixin adds to every audited form.
HISTORY_BUTTON = "action_open_audit_history"

# Why a place cannot be reached: the person has no screen for the document type, their form does not show it, it is
# not shown in the record's state, it cannot be changed now, or it is not a place of the form.
REASON_NO_SCREEN = "no_screen"
REASON_HIDDEN = "hidden"
REASON_NOT_NOW = "not_now"
REASON_READ_ONLY = "read_only"
REASON_UNKNOWN = "unknown"

# The kinds of a step, which the web side reads to bring its place into view.
STEP_MENU = "menu"
STEP_OPEN = "open"
STEP_NEW = "new"
STEP_TAB = "tab"
STEP_FIELD = "field"
STEP_LINE = "line"
STEP_BUTTON = "button"
STEP_CONFIRM = "confirm"
STEP_SAVE = "save"
STEP_ACTION_MENU = "action_menu"
STEP_CHATTER = "chatter"
STEP_SELECT = "select"
STEP_PORTAL = "portal"

# The values an expression of a view is true for, written as a constant.
ALWAYS = ("1", "True", "true")
NEVER = ("", "0", "False", "false")
# The widgets of a field that holds a file.
FILE_WIDGETS = ("many2many_binary", "binary", "image", "pdf_viewer", "signature")
# What joins the items of a menu path in a step.
MENU_SEPARATOR = " › "

# How much of a how-to phrasing's weight a request must share to be its entry, from 0 to 1.
HOWTO_MATCH = 0.6
# The most steps a guide gives; the menu step goes first when there are more, since the guide's button opens the screen.
GUIDE_STEPS = 4
# Words that ask to delete, remove or cancel something, in English and in Vietnamese, with their marks: a request with
# one matches only an entry whose phrasings have one, so a request to delete never lands on an entry that creates. Bỏ
# counts only with its mark, as bo without one may be bộ (part) or bổ (add).
HOWTO_REMOVE_WORDS = frozenset(["delete", "remove", "erase", "cancel", "xoá", "xóa", "xoa", "hủy", "huỷ", "huy", "bỏ"])
# Words of a request that say nothing of what the person wants to do, in English and in Vietnamese without marks.
HOWTO_COMMON_WORDS = frozenset(
    [
        "a",
        "an",
        "the",
        "to",
        "of",
        "on",
        "in",
        "for",
        "my",
        "this",
        "that",
        "it",
        "is",
        "i",
        "me",
        "how",
        "do",
        "can",
        "where",
        "what",
        "want",
        "please",
        "with",
        "and",
        "or",
        "be",
        "by",
        "toi",
        "minh",
        "cho",
        "cua",
        "lam",
        "sao",
        "nao",
        "o",
        "dau",
        "duoc",
        "khong",
        "mot",
        "cac",
        "nay",
        "va",
        "la",
        "muon",
        "giup",
        "voi",
        "di",
        "nhe",
    ]
)
