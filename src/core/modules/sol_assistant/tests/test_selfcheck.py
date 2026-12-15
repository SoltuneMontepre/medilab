import json
import sys
import tempfile
import types
from pathlib import Path
from unittest.mock import patch

from odoo.tests import TransactionCase, tagged

from odoo.addons.sol_assistant.constants.guide import GUIDE_FOLDER, HELP_FOLDER, INDEX_FILE, PROFILES
from odoo.addons.sol_assistant.constants.screens import HOWTO_FOLDER
from odoo.addons.sol_assistant.constants.situations import SITUATIONS_FOLDER
from odoo.addons.sol_assistant.services import screens
from odoo.addons.sol_assistant.services.parts import selfcheck

DECLARED = "from odoo.addons.sol_assistant.services.operations import assistant_operation\n\n"


def write(root, relative, text):
    """Write a file of a made-up module tree, with its folders."""
    path = Path(root, relative)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def write_json(root, folder, file, value):
    write(root, f"{folder}/{file}", json.dumps(value))


def problems(found):
    return {(item["kind"], item["owner_file"], item["name"]) for item in found}


@tagged("post_install", "-at_install")
class SelfcheckFilesTest(TransactionCase):
    def test_a_name_declared_twice_is_found_in_the_second_file(self):
        with tempfile.TemporaryDirectory() as root:
            for name in ("first", "second"):
                write(
                    root,
                    f"operations/{name}.py",
                    f'{DECLARED}USES = []\nTITLE = "order.read"\nassistant_operation(TITLE, None, None, "read")\n',
                )
            found, declaring = selfcheck.declarations(Path(root))
        self.assertEqual(declaring, ["operations/first.py", "operations/second.py"])
        self.assertEqual(problems(found), {("duplicate", "operations/second.py", "order.read")})
        self.assertIn("operations/first.py:5", found[0]["problem"])

    def test_a_change_without_a_summary_or_a_confirmation_is_found(self):
        with tempfile.TemporaryDirectory() as root:
            write(
                root,
                "operations/orders.py",
                f'{DECLARED}USES = []\nassistant_operation("order.cancel", None, None, "write", summary=None)\n'
                'assistant_operation("order.post", None, None, "write", summary=str, confirmation=str)\n',
            )
            found, _declaring = selfcheck.declarations(Path(root))
        self.assertEqual(problems(found), {("declaration", "operations/orders.py", "order.cancel")})
        self.assertEqual(
            sorted(item["problem"] for item in found),
            ["changes something and has no confirmation", "changes something and has no summary"],
        )

    def test_a_file_that_declares_without_uses_is_a_warning_and_one_that_declares_nothing_is_not_found(self):
        with tempfile.TemporaryDirectory() as root:
            write(root, "operations/orders.py", f'{DECLARED}assistant_operation("order.read", None, None, "read")\n')
            write(root, "operations/helpers.py", "VALUE = 1\n")
            found, declaring = selfcheck.declarations(Path(root))
        self.assertEqual(declaring, ["operations/orders.py"])
        self.assertEqual(problems(found), {("no-uses", "operations/orders.py", "orders")})
        self.assertEqual(selfcheck.failing(found), [])

    def test_an_index_entry_with_a_missing_file_or_an_unknown_category_profile_or_role_is_found(self):
        profiles = [profile for profile, _title in PROFILES]
        with tempfile.TemporaryDirectory() as root:
            write(root, f"{GUIDE_FOLDER}/core.md", "")
            for profile in profiles:
                write(root, f"{GUIDE_FOLDER}/{profile}.md", "")
            write_json(
                root,
                GUIDE_FOLDER,
                INDEX_FILE,
                {
                    "core": {"file": "core.md"},
                    "categories": [{"id": "tasks"}, {"id": "today", "default_for": ["nobody"]}],
                    "profiles": [{"id": profile, "role_guide": f"{profile}.md"} for profile in profiles],
                    "parts": [{"id": "billing", "file": "billing.md", "category": "money"}],
                },
            )
            write_json(root, HELP_FOLDER, INDEX_FILE, {"topics": [{"file": "missing.md"}]})
            write(root, f"{SITUATIONS_FOLDER}/late.md", "")
            write_json(
                root,
                SITUATIONS_FOLDER,
                INDEX_FILE,
                {
                    "situations": [
                        {
                            "id": "late",
                            "file": "late.md",
                            "category": "tasks",
                            "roles": ["any", "customer"],
                            "ways_out": [{"id": "call", "roles": ["driver"]}],
                        }
                    ]
                },
            )
            write_json(root, HOWTO_FOLDER, INDEX_FILE, {"document_types": [{"id": "order", "file": "order.json"}]})
            found = selfcheck.indexes(Path(root))
        guide = f"{GUIDE_FOLDER}/{INDEX_FILE}"
        self.assertEqual(
            problems(found),
            {
                ("index", guide, "today"),
                ("index", guide, "billing"),
                ("index", f"{HELP_FOLDER}/{INDEX_FILE}", "missing.md"),
                ("index", f"{SITUATIONS_FOLDER}/{INDEX_FILE}", "late/call"),
                ("index", f"{HOWTO_FOLDER}/{INDEX_FILE}", "order"),
            },
        )
        self.assertEqual(len([item for item in found if item["name"] == "billing"]), 2)

    def test_the_assistants_own_files_load_and_its_indexes_match(self):
        found, _declaring = selfcheck.declarations()
        self.assertFalse([item for item in found if item["kind"] in ("duplicate", "declaration")])
        self.assertEqual(selfcheck.indexes(), [])


@tagged("post_install", "-at_install")
class SelfcheckDatabaseTest(TransactionCase):
    def test_a_path_is_followed_along_relational_fields_to_a_field_or_a_method(self):
        self.assertIsNone(selfcheck._path_problem(self.env, "res.partner", "country_id.code"))
        self.assertIsNone(selfcheck._path_problem(self.env, "res.partner", "country_id.write", methods=True))
        self.assertEqual(
            selfcheck._path_problem(self.env, "res.partner", "country_id.write"), "res.country has no field write"
        )
        self.assertEqual(
            selfcheck._path_problem(self.env, "res.partner", "name.code"), "res.partner has no relational field name"
        )
        self.assertEqual(selfcheck._path_problem(self.env, "no.model", "name"), "the model no.model does not exist")

    def test_each_uses_entry_is_found_on_the_models(self):
        module = types.ModuleType("selfcheck_case")
        vars(module)[selfcheck.USES] = [("res.partner", "name"), ("res.partner", "missing_name"), ("res.partner",)]
        owner = "operations/selfcheck_case.py"
        with patch.dict(sys.modules, {f"{selfcheck.PACKAGE}.operations.selfcheck_case": module}):
            found = selfcheck.uses(self.env, [owner])
        self.assertEqual(
            problems(found),
            {("uses", owner, "res.partner.missing_name"), ("uses", owner, "('res.partner',)")},
        )

    def test_a_file_that_does_not_import_is_found(self):
        found = selfcheck.uses(self.env, ["operations/selfcheck_missing.py"])
        self.assertEqual([item["kind"] for item in found], ["import"])

    def _board_findings(self, screen, entries):
        with tempfile.TemporaryDirectory() as root:
            write_json(
                root,
                HOWTO_FOLDER,
                INDEX_FILE,
                {"document_types": [{"id": "board", "file": "board.json", "module": "base", "model": None}]},
            )
            write_json(
                root,
                HOWTO_FOLDER,
                "board.json",
                {"module": "base", "model": None, "screen": screen, "entries": entries},
            )
            with patch.object(selfcheck, "MODULE", Path(root)):
                return selfcheck.howto(self.env)

    def test_a_board_with_no_form_model_can_use_its_screen_action(self):
        found = self._board_findings(
            {"action": "base.action_partner_form"},
            [{"id": "board.open", "target": {"kind": "screen", "name": "open"}}],
        )
        self.assertEqual(found, [])

    def test_a_board_reports_broken_screen_and_entry_references(self):
        found = self._board_findings(
            {
                "action": "base.action_partner_form",
                "menu": ["Missing menu"],
                "layout": {"buttons": [{"name": "broken", "runs": "res.partner.action_missing"}]},
            },
            [
                {
                    "id": "board.open",
                    "target": {"kind": "screen", "action": "base.missing_board_action"},
                    "by_state": [{"target": {"kind": "screen", "action": "base.missing_state_action"}}],
                }
            ],
        )
        self.assertCountEqual(
            [(item["name"], item["problem"]) for item in found],
            [
                ("board", "no menu Missing menu opens the action base.action_partner_form"),
                (
                    "board",
                    "the button broken runs res.partner.action_missing: res.partner has no field or method action_missing",
                ),
                ("board.open", "opens the action base.missing_board_action, which does not exist"),
                ("board.open", "opens the action base.missing_state_action, which does not exist"),
            ],
        )

    def test_a_target_is_found_on_the_forms_of_its_model(self):
        forms = selfcheck._forms(self.env, "res.partner")
        target = selfcheck._target_problem
        self.assertIsNone(target(self.env, "res.partner", forms, {"kind": "field", "name": "email"}, "base"))
        self.assertEqual(
            target(self.env, "res.partner", forms, {"kind": "field", "name": "missing_name"}, "base"),
            "res.partner has no field missing_name",
        )
        self.assertEqual(
            target(self.env, "res.partner", forms, {"kind": "button", "name": "action_missing"}, "base"),
            "res.partner has no method action_missing",
        )
        self.assertEqual(
            target(self.env, "res.partner", forms, {"kind": "action_menu", "name": "missing_action"}, "base"),
            "names the action missing_action, which does not exist",
        )

    def test_a_row_button_is_valid_only_under_its_related_field(self):
        model = "medilab.sample.test"
        forms = selfcheck._forms(self.env, model)
        target = {"kind": "line", "field": "booking_ids", "name": "action_start"}
        self.assertIsNone(selfcheck._target_problem(self.env, model, forms, target, "sol_laboratory"))
        other_field = {**target, "field": "result_ids"}
        self.assertIsNotNone(selfcheck._target_problem(self.env, model, forms, other_field, "sol_laboratory"))

    def test_guidance_clicks_the_row_button_without_adding_or_saving_a_row(self):
        model = "medilab.sample.test"
        target = {"kind": "line", "field": "booking_ids", "name": "action_start"}
        layout = screens.layout_of(self.env, model)
        guide = screens._on_line(self.env, model, target, None, layout, None, [])
        self.assertEqual(guide["focus"]["field"], "booking_ids")
        self.assertIn(("button", "action_start"), [(step["kind"], step["name"]) for step in guide["steps"]])
        self.assertFalse(any(step["kind"] in {"line", "save"} for step in guide["steps"]))

    def test_guidance_keeps_a_hidden_row_button_unreachable(self):
        model = "medilab.sample.test"
        target = {"kind": "line", "field": "booking_ids", "name": "action_start"}
        layout = {"fields": [{"name": "booking_ids", "tab": None}]}
        guide = screens._on_line(self.env, model, target, None, layout, None, [])
        self.assertFalse(guide["reachable"])
        self.assertEqual(guide["steps"], [])
