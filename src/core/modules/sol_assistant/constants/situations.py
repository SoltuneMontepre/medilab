"""The situation guides: where they are, how a guide's parts are named and how many a lookup answers with."""

from odoo.addons.sol_assistant.constants.guide import PROFILE_HEAD_OF_DEPARTMENT, PROFILE_LAB_HEAD

SITUATIONS_FOLDER = "data/situations"
# The module of a situation that every module shares, which is found whatever is installed.
MODULE_SHARED = "shared"
# A way out that anyone the situation involves may take.
ROLE_ANY = "any"
# The profiles a profile also acts as: the Lab Head has every feature of a head of department.
ALSO_ACTS_AS = {PROFILE_LAB_HEAD: (PROFILE_HEAD_OF_DEPARTMENT,)}
# How many situations a lookup answers with at most, and the score a situation needs to be one of them.
SITUATIONS_FOUND = 3
SITUATION_MIN_SCORE = 1
# What a situation scores more when it is about the record the person names, or in an area of their conversation.
RECORD_BONUS = 1
CATEGORY_BONUS = 0.5

# The headings of a guide's parts and the keys they are answered under.
PART_WHEN = "when_applies"
PART_BY_ITSELF = "done_by_itself"
PART_WAYS_OUT = "ways_out"
PART_NOT_ALLOWED = "not_allowed"
PART_WHO_DECIDES = "who_decides"
PARTS = {
    "When this applies": PART_WHEN,
    "What MediLab does by itself": PART_BY_ITSELF,
    "Ways out": PART_WAYS_OUT,
    "Not allowed": PART_NOT_ALLOWED,
    "Who decides": PART_WHO_DECIDES,
}
# The words that start the fields of a way out in a guide.
WAY_WHO = "Who:"
WAY_CONSEQUENCE = "Consequence:"
WAY_NEEDS = "Needs first:"
