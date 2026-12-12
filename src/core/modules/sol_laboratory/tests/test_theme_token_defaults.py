import re
from pathlib import Path

from odoo.modules.module import get_module_path
from odoo.tests import TransactionCase, tagged

THEME_MODULE = "sol_theme"
TOKEN_DEFAULTS = "static/src/system/token_defaults.scss"
TOKEN_USE = re.compile(r"\$ml-[a-z0-9-]+")
TOKEN_DEFINITION = re.compile(r"^\s*(\$ml-[a-z0-9-]+)\s*:", re.MULTILINE)


@tagged("post_install", "-at_install")
class TestThemeTokenDefaults(TransactionCase):
    """Every theme token a MediLab stylesheet uses has a value when sol_theme is not installed."""

    def test_every_token_used_outside_the_theme_has_a_default(self):
        defaults_file = Path(get_module_path("sol_laboratory")) / TOKEN_DEFAULTS
        defaults = set(TOKEN_DEFINITION.findall(defaults_file.read_text(encoding="utf-8")))
        modules = self.env["ir.module.module"].search([("name", "=like", "sol\\_%"), ("name", "!=", THEME_MODULE)])
        missing = {}
        for module in modules:
            path = get_module_path(module.name)
            if not path:
                continue
            for stylesheet in Path(path, "static").rglob("*.scss"):
                if stylesheet == defaults_file:
                    continue
                text = stylesheet.read_text(encoding="utf-8")
                own = set(TOKEN_DEFINITION.findall(text))
                lacking = set(TOKEN_USE.findall(text)) - own - defaults
                if lacking:
                    missing[str(stylesheet.relative_to(path))] = sorted(lacking)
        self.assertFalse(missing, f"Theme tokens without a default in {TOKEN_DEFAULTS}: {missing}")
