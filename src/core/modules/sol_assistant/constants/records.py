"""How the panel shows a record as a chip."""

from odoo.addons.sol_laboratory.constants.models import (
    MODEL_CHANGE_REQUEST,
    MODEL_DEPARTMENT,
    MODEL_MACHINE,
    MODEL_MACHINE_BOOKING,
    MODEL_PERSON,
    MODEL_SAMPLE,
    MODEL_SAMPLE_TEST,
    MODEL_SAMPLE_TYPE,
    MODEL_TASK,
    MODEL_TEST_REPORT,
    MODEL_TEST_REQUEST,
    MODEL_TEST_RESULT,
)

# The icon of each document type's chip; a type not named shows DEFAULT_ICON. sale.order is E-commerce's quotation,
# named by its model since the assistant does not depend on E-commerce.
RECORD_ICONS = {
    MODEL_TASK: "task_alt",
    MODEL_PERSON: "person",
    MODEL_DEPARTMENT: "groups",
    MODEL_SAMPLE: "water_drop",
    MODEL_SAMPLE_TEST: "experiment",
    MODEL_TEST_REQUEST: "assignment",
    MODEL_TEST_RESULT: "science",
    MODEL_TEST_REPORT: "article",
    MODEL_CHANGE_REQUEST: "edit_document",
    MODEL_MACHINE: "precision_manufacturing",
    MODEL_MACHINE_BOOKING: "calendar_today",
    "sale.order": "receipt_long",
}
DEFAULT_ICON = "description"
# The document types people name by their name, not their code, such as Nước uống for the sample type LM.0011: their
# chips have no code, so they show and are named by their name.
NAMED_BY_NAME = {MODEL_SAMPLE_TYPE}
# The fields that hold a record's status, the first one a record has being shown.
STATUS_FIELDS = ("status", "state")
# The most chips an answer gives.
RECORDS_PER_ANSWER = 60
# The most facts a chip shows under it in a list.
FACTS_PER_CHIP = 3
