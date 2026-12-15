import ast
import importlib
import inspect
import textwrap
from contextlib import ExitStack
from unittest.mock import patch

from odoo.tests import TransactionCase, tagged

from odoo.addons.sol_demo import hooks


@tagged("post_install", "-at_install")
class TestDemoResultMachines(TransactionCase):
    """Seeded results have no raw data file and are booked on whichever machine is free when the demo is seeded."""

    def test_the_raw_data_requirement_comes_after_every_seed(self):
        tree = ast.parse(textwrap.dedent(inspect.getsource(hooks.seed_demo)))
        seeds = [
            (node.module, alias.name)
            for node in ast.walk(tree)
            if isinstance(node, ast.ImportFrom)
            for alias in node.names
        ]
        calls = []
        with ExitStack() as stack:
            for module, name in seeds:
                target = importlib.import_module(f"odoo.addons.sol_demo.{module}")
                stack.enter_context(
                    patch.object(target, name, side_effect=lambda *_arguments, name=name: calls.append(name))
                )
            hooks.seed_demo(self.env)

        self.assertEqual(len(calls), len(seeds))
        self.assertEqual(calls[-1], "require_raw_data")
