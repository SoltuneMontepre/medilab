from unittest.mock import patch

from odoo.tests import TransactionCase, tagged

from odoo.addons.sol_assistant.constants.screens import (
    REASON_HIDDEN,
    STEP_BUTTON,
    STEP_CONFIRM,
    STEP_FIELD,
    STEP_LINE,
    STEP_MENU,
    STEP_OPEN,
    STEP_SAVE,
    STEP_TAB,
    TARGET_LINE,
)
from odoo.addons.sol_assistant.services import screens

SCREEN = {"action": "base.action_partner_form", "menu": ["Contacts"], "url": "/odoo/contacts", "path": "contacts"}
LINES = {
    "name": "child_ids",
    "label": "Contacts",
    "type": "one2many",
    "widget": "",
    "tab": "contacts",
    "shows": True,
    "editable": True,
    "required": False,
    "line_buttons": [{"name": "action_archive", "label": "Archive", "confirm": True}],
}
LAYOUT = {
    "tabs": [{"name": "contacts", "label": "Contacts & Addresses", "shows": True}],
    "fields": [LINES],
    "buttons": [],
}


@tagged("post_install", "-at_install")
class ScreenLinesTest(TransactionCase):
    """The steps to a line of an embedded list: its row button, or a new line and the field to fill in."""

    def locate(self, target, layout=LAYOUT):
        with (
            patch.object(screens, "screen_of", return_value=SCREEN),
            patch.object(screens, "layout_of", return_value=layout),
        ):
            return screens.locate(self.env, "res.partner", {"kind": TARGET_LINE, "field": "child_ids", **target})

    def kinds(self, located):
        return [step["kind"] for step in located["steps"]]

    def test_a_row_button_with_a_confirmation_is_clicked_then_confirmed(self):
        located = self.locate({"name": "action_archive"})
        self.assertTrue(located["reachable"])
        self.assertEqual(self.kinds(located), [STEP_MENU, STEP_OPEN, STEP_TAB, STEP_BUTTON, STEP_CONFIRM])
        self.assertEqual(located["focus"]["field"], "child_ids")

    def test_a_field_of_the_line_is_filled_in_on_a_new_line(self):
        located = self.locate({"name": "email"})
        self.assertTrue(located["reachable"])
        self.assertEqual(self.kinds(located), [STEP_MENU, STEP_OPEN, STEP_TAB, STEP_LINE, STEP_FIELD, STEP_SAVE])
        self.assertEqual(located["steps"][-2]["name"], "email")

    def test_a_new_line_without_a_field_is_added_then_saved(self):
        located = self.locate({})
        self.assertEqual(self.kinds(located), [STEP_MENU, STEP_OPEN, STEP_TAB, STEP_LINE, STEP_SAVE])

    def test_a_name_the_line_does_not_have_is_hidden(self):
        located = self.locate({"name": "no_such_field"})
        self.assertFalse(located["reachable"])
        self.assertEqual(located["reason"], REASON_HIDDEN)

    def test_a_form_the_person_cannot_read_is_hidden(self):
        located = self.locate({"name": "email"}, layout=None)
        self.assertFalse(located["reachable"])
        self.assertEqual(located["reason"], REASON_HIDDEN)
        self.assertEqual(self.kinds(located), [STEP_MENU, STEP_OPEN])
