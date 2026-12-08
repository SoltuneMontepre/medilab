"""The application guide the assistant is given: where its files are, the categories of the operations and the
profiles of the roles."""

# The folders of the guide and the help topics, in the module, and the index each has.
GUIDE_FOLDER = "data/guide"
HELP_FOLDER = "data/help"
INDEX_FILE = "index.json"

# The modules the assistant leaves out as if they did not exist, whether or not they are installed: no part, help
# topic, category or operation of theirs is given. A help topic drawn from their documents is left out too, and a line
# of the guide or of a help topic that names one of their words.
LEFT_OUT_MODULES = ("sol_inventory",)
LEFT_OUT_SOURCES = ("docs/functional/inventory_module/",)
LEFT_OUT_WORDS = ("inventory",)

# The category of the operations every turn is given, whatever the person asks about.
CATEGORY_ALWAYS = "always"
# The categories of a person whose roles give no profile.
DEFAULT_CATEGORIES = ("tasks", "today")
# The tokens of guide parts a conversation may load beyond the core and the role guides.
GUIDE_BUDGET_PARAMETER = "sol_assistant.guide_tokens"
DEFAULT_GUIDE_BUDGET = 1500
# How many of the latest messages the operations they called choose categories from.
RECENT_MESSAGES = 12
# How many help topics help.find answers with at most.
HELP_TOPICS = 3
# The letters of a keyword without its Vietnamese marks up to which it is found only with them.
SHORT_KEYWORD = 3

PROFILE_TESTER = "tester"
PROFILE_HEAD_OF_DEPARTMENT = "head-of-department"
PROFILE_LAB_HEAD = "lab-head"
PROFILE_SALES = "sales"
PROFILE_ACCOUNTANT = "accountant"
PROFILE_SAMPLE_DELIVERY_STAFF = "sample-delivery-staff"
PROFILE_ADMINISTRATOR = "administrator"
PROFILES = [
    (PROFILE_TESTER, "Tester"),
    (PROFILE_HEAD_OF_DEPARTMENT, "Head of Department"),
    (PROFILE_LAB_HEAD, "Lab Head"),
    (PROFILE_SALES, "Sales"),
    (PROFILE_ACCOUNTANT, "Accountant"),
    (PROFILE_SAMPLE_DELIVERY_STAFF, "Sample Delivery Staff"),
    (PROFILE_ADMINISTRATOR, "Administrator"),
]
# The profile of a role that sets none, from the first of its permissions found here: a document type and an action,
# or an action on any document type. The administrator role is the administrator profile.
PROFILE_PERMISSIONS = (
    ("medilab.change.request", "sign", PROFILE_LAB_HEAD),
    ("medilab.test.report", "sign", PROFILE_LAB_HEAD),
    ("medilab.priority.review", "edit", PROFILE_LAB_HEAD),
    ("medilab.machine.booking", "edit", PROFILE_HEAD_OF_DEPARTMENT),
    ("sale.order", "edit", PROFILE_SALES),
    (None, "invoice", PROFILE_ACCOUNTANT),
    ("medilab.invoice.adjustment", "edit", PROFILE_ACCOUNTANT),
    ("medilab.reconciliation.day", "edit", PROFILE_ACCOUNTANT),
    ("medilab.handover.record", "create", PROFILE_SAMPLE_DELIVERY_STAFF),
    ("medilab.test.report", "deliver", PROFILE_SAMPLE_DELIVERY_STAFF),
    ("medilab.test.result", "sign", PROFILE_TESTER),
    ("medilab.test.result", "edit", PROFILE_TESTER),
)
ADMINISTRATOR_ROLE = "administrator"
# The operation that gives a turn the operations and the guide of another area.
TOOLS_MORE = "tools.more"
# The operations whose answers are shown as the card of where the person does what the assistant cannot, and as a
# question.
GUIDE_WHERE = "guide.where"
QUESTION_ASK = "question.ask"
# The look-ups of the guide and of help, which a turn makes once when one answers.
LOOKUPS = frozenset({"guide.read", "help.find"})
# The operations of a turn that answers from the guide: a reply after only these, or after none, is a help answer.
HELP_OPERATIONS = LOOKUPS | {TOOLS_MORE}
# The words a help answer holds at most, unless the person asked for detail or steps, and the items of any list.
HELP_WORDS = 60
LIST_ITEMS = 5
# The words from which a text written with a look-up of the guide or of help answers already, and is not a lead-in.
ANSWERED_WORDS = 12
