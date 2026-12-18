"""assistant:check: check that the assistant's operations, reads, how-to catalogue and indexes still match MediLab's
models, views, actions and menus, with the self-check of sol_assistant in an Odoo shell on a local database. Runs on
the host from the repository root. It first checks the assistant's own files without Odoo: when an operation name is
declared twice or a changing operation has no summary or confirmation, Odoo cannot load the module, so it stops there.
Prints one line per finding and exits with 1 when there is any but a warning: an operations file that names no USES
yet is printed and does not fail.

Usage: python tools/scripts/assistant_check.py [--database NAME] [--files]
--database names the database, medilab by default; --files checks only the assistant's files, without Odoo.
"""

import importlib
import subprocess
import sys
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MODULES = ROOT / "src/core/modules"
ASSISTANT = MODULES / "sol_assistant"
PACKAGE = "odoo.addons.sol_assistant"
# The code the Odoo shell runs: the self-check, with the shell's environment.
SHELL_CODE = (
    "from odoo.addons.sol_assistant.services.parts.selfcheck import main\nmain(env)\n"
)
# The findings after which Odoo cannot load sol_assistant.
LOAD_BREAKING = ("duplicate", "declaration")


def file_checks():
    """The self-check's module, loaded without Odoo: its packages are made empty so that no model is imported."""
    for name, path in (("odoo", None), ("odoo.addons", MODULES)):
        module = sys.modules.setdefault(name, types.ModuleType(name))
        module.__path__ = [str(path)] if path else []
    for folder in [
        ASSISTANT,
        *(init.parent for init in ASSISTANT.rglob("__init__.py")),
    ]:
        name = ".".join([PACKAGE, *folder.relative_to(ASSISTANT).parts])
        package = types.ModuleType(name)
        package.__path__ = [str(folder)]
        sys.modules[name] = package
    return importlib.import_module(f"{PACKAGE}.services.parts.selfcheck")


def main(argv):
    database = (
        argv[argv.index("--database") + 1] if "--database" in argv[:-1] else "medilab"
    )
    selfcheck = file_checks()
    found, _declaring = selfcheck.declarations()
    found += selfcheck.indexes()
    if "--files" in argv or any(item["kind"] in LOAD_BREAKING for item in found):
        for item in found:
            print(selfcheck.line(item))
        if closing := selfcheck.summary(found):
            print(closing)
        if any(item["kind"] in LOAD_BREAKING for item in found):
            print(
                "[ERROR] Odoo cannot load sol_assistant until these are fixed.",
                file=sys.stderr,
            )
        return 1 if selfcheck.failing(found) else 0
    command = [
        sys.executable,
        "tools/scripts/local_compose.py",
        "run",
        "--rm",
        "-T",
        "odoo",
        "odoo",
        "shell",
        "-d",
        database,
        "--log-level=warn",
    ]
    return subprocess.run(
        command, cwd=ROOT, input=SHELL_CODE, text=True, check=False
    ).returncode


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
