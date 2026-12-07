"""The operations files, each loaded on its own: one that does not load is switched off and logged, and the others
and the module still load. The generated lists and reads of documents load last, so a name declared by hand is never
taken by them."""

import pkgutil

from odoo.addons.sol_assistant.services.operations import load_file

GENERATED = "documents"

for _name in [*sorted(info.name for info in pkgutil.iter_modules(__path__) if info.name != GENERATED), GENERATED]:
    load_file(f"{__name__}.{_name}")
