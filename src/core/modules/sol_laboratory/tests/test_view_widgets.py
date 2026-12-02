import re
from pathlib import Path

from lxml import etree

from odoo.modules.module import get_module_path
from odoo.tests import TransactionCase, tagged

FIELD_REGISTRY = re.compile(r"""category\(\s*["']fields["']\s*\)""")
REGISTERED = re.compile(r"""\.add\(\s*["']([\w.]+)["']""")


@tagged("post_install", "-at_install")
class TestViewWidgets(TransactionCase):
    """Every field widget a Laboratory view names exists in the web client."""

    def registered_widgets(self):
        names = set()
        modules = self.env["ir.module.module"].search([("state", "=", "installed")])
        for module in modules:
            path = module.name and get_module_path(module.name, display_warning=False)
            static = Path(path, "static", "src") if path else None
            if not static or not static.is_dir():
                continue
            for script in static.rglob("*.js"):
                source = script.read_text(encoding="utf-8", errors="ignore")
                if FIELD_REGISTRY.search(source):
                    names.update(name.rsplit(".", 1)[-1] for name in REGISTERED.findall(source))
        return names

    def test_every_field_widget_is_registered(self):
        registered = self.registered_widgets()
        views = self.env["ir.model.data"].search([("module", "=", "sol_laboratory"), ("model", "=", "ir.ui.view")])
        missing = []
        for data in views:
            view = self.env["ir.ui.view"].browse(data.res_id)
            source = view.arch_db
            if view.type == "qweb" or not source:
                continue
            arch = etree.fromstring(source.encode())
            for field in arch.iter("field"):
                widget = field.get("widget")
                if widget and widget not in registered:
                    missing.append(f"{data.name}: {field.get('name')} uses {widget}")

        self.assertFalse(missing, "\n".join(missing))
