import types
from unittest.mock import patch

from odoo.exceptions import AccessError
from odoo.tests import TransactionCase, tagged

from odoo.addons.sol_assistant.constants.operations import SIGNING_METHODS, TIER_CONFIRM, TIER_READ, TIER_WRITE, TIERS
from odoo.addons.sol_assistant.services import operations
from odoo.addons.sol_assistant.services.operations import assistant_operation, declared_operations

SCHEMA = {"type": "object", "properties": {}}


def reached_names(function, seen=None):
    """The names a function's code uses, with those of the functions it calls by a name of its module or of its
    closure, at any depth."""
    seen = seen if seen is not None else set()
    if function in seen:
        return set()
    seen.add(function)
    names = set()
    codes = [function.__code__]
    while codes:
        code = codes.pop()
        names |= set(code.co_names)
        codes += [constant for constant in code.co_consts if isinstance(constant, types.CodeType)]
    called = [function.__globals__.get(name) for name in names]
    called += [cell.cell_contents for cell in function.__closure__ or ()]
    for found in called:
        if isinstance(found, types.FunctionType):
            names |= reached_names(found, seen)
    return names


@tagged("post_install", "-at_install")
class OperationRegistryTest(TransactionCase):
    def test_every_operation_has_a_tier_and_a_change_has_a_summary(self):
        for name, operation in declared_operations().items():
            with self.subTest(operation=name):
                self.assertTrue(callable(operation.tier) or operation.tier in TIERS)
                if operation.changes:
                    self.assertIsNotNone(operation.summary)

    def test_an_operation_without_a_tier_or_a_summary_is_refused(self):
        with self.assertRaises(ValueError):
            assistant_operation("task.check", "Check.", SCHEMA, None)
        with self.assertRaises(ValueError):
            assistant_operation("test.change", "Assign.", SCHEMA, TIER_WRITE)
        self.assertNotIn("task.check", declared_operations())

    def test_an_operation_never_runs_with_full_rights(self):
        self.assertTrue(self.env.su)
        with self.assertRaises(AccessError):
            declared_operations()["task.list"].run(self.env, {"list": "open"})

    def test_no_write_or_confirm_operation_reaches_a_signing_method(self):
        for name, operation in declared_operations().items():
            if callable(operation.tier) or operation.tier in (TIER_WRITE, TIER_CONFIRM):
                with self.subTest(operation=name):
                    self.assertFalse(reached_names(operation.handler) & SIGNING_METHODS)

    def test_the_check_finds_a_signing_method_behind_a_helper(self):
        def sign(record):
            return record.action_sign()

        def handler(env, arguments):
            return sign(env["medilab.sample.test"])

        self.assertIn("action_sign", reached_names(handler))

    def test_the_registry_offers_a_change_only_outside_read_only(self):
        def assign(env, arguments):
            return {}

        with patch.dict(operations._OPERATIONS):
            assistant_operation(
                "test.change",
                "Assign.",
                SCHEMA,
                TIER_WRITE,
                category="tasks",
                summary=assign,
                confirmation=lambda *_: "Done.",
            )(assign)
            try:
                self.assertNotIn("test.change", operations.offered_operations(self.env, "read_only"))
                self.assertIn("test.change", operations.offered_operations(self.env, "act"))
                self.assertEqual(declared_operations()["task.read"].tier, TIER_READ)
            finally:
                declared_operations.cache_clear()
        declared_operations.cache_clear()
