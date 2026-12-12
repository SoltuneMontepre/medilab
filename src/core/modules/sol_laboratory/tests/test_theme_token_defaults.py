import re
from pathlib import Path

from odoo.tests import TransactionCase, tagged

THEME_MODULE = "sol_theme"
MODULES = Path(__file__).resolve().parents[2]
TOKEN_DEFAULTS = MODULES / "sol_laboratory" / "static" / "src" / "system" / "token_defaults.scss"
TOKEN_USE = re.compile(r"\$ml-[a-z0-9-]+")
TOKEN_DEFINITION = re.compile(r"^\s*(\$ml-[a-z0-9-]+)\s*:", re.MULTILINE)


@tagged("post_install", "-at_install")
class TestThemeTokenDefaults(TransactionCase):
    """Every theme token a MediLab stylesheet uses has a value when sol_theme is not installed."""

    def test_every_token_used_outside_the_theme_has_a_default(self):
        defaults = set(TOKEN_DEFINITION.findall(TOKEN_DEFAULTS.read_text(encoding="utf-8")))
        missing = {}
        for module in MODULES.glob("sol_*"):
            if module.name == THEME_MODULE:
                continue
            for stylesheet in module.glob("static/**/*.scss"):
                if stylesheet == TOKEN_DEFAULTS:
                    continue
                text = stylesheet.read_text(encoding="utf-8")
                lacking = set(TOKEN_USE.findall(text)) - set(TOKEN_DEFINITION.findall(text)) - defaults
                if lacking:
                    missing[str(stylesheet.relative_to(MODULES))] = sorted(lacking)
        self.assertFalse(missing, f"Theme tokens without a default in {TOKEN_DEFAULTS.name}: {missing}")
