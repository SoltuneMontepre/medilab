"""assistant:replay: replay the assistant's cases against Bedrock in an Odoo shell on this checkout's local demo database,
or only check the case files with --dry-run. Runs on the host from the repository root; the live run needs
BEDROCK_API_KEY and BEDROCK_REGION in its environment, which the task gives it through `doppler run`.

Usage: python tools/scripts/assistant_replay.py [--case ID] [--area AREA] [--model [STAGE=]MODEL] [--verbose]
       [--output FILE] [--dry-run]
The JSON report goes to .local/assistant-replay/, which Git ignores.
"""

import importlib.util
import os
import shlex
import subprocess
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
REPLAY = ROOT / "src/core/modules/sol_assistant/replay"
REPORTS = ROOT / ".local/assistant-replay"
CONTAINER_REPORTS = "/opt/medilab/replay"
# The code the Odoo shell runs: the runner, with the shell's environment.
SHELL_CODE = "from odoo.addons.sol_assistant.replay.runner import main\nmain(env)\n"


def check_cases(argv):
    """Load and check the case files without Odoo, as the dry run does."""
    spec = importlib.util.spec_from_file_location("replay_cases", REPLAY / "cases.py")
    cases = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(cases)
    value = {
        option: argv[argv.index(option) + 1]
        for option in ("--case", "--area")
        if option in argv[:-1]
    }
    try:
        found = cases.load(case_id=value.get("--case"), area=value.get("--area"))
    except cases.CaseError as error:
        print(f"[ERROR] {error}", file=sys.stderr)
        return 1
    areas = Counter(case.area for case in found)
    print(
        f"{len(found)} cases are valid: "
        + ", ".join(f"{area} {count}" for area, count in sorted(areas.items()))
        + "."
    )
    return 0


def replay(argv):
    """Run the runner in a one-off Odoo container of this checkout, with the report folder mounted."""
    if not (os.environ.get("BEDROCK_API_KEY") and os.environ.get("BEDROCK_REGION")):
        print(
            "[ERROR] BEDROCK_API_KEY or BEDROCK_REGION is missing. Run: task assistant:replay, which reads them from Doppler.",
            file=sys.stderr,
        )
        return 1
    REPORTS.mkdir(parents=True, exist_ok=True)
    command = [
        sys.executable,
        "tools/scripts/local_compose.py",
        "run",
        "--rm",
        "-T",
        "-v",
        f"{REPORTS.as_posix()}:{CONTAINER_REPORTS}",
        "-e",
        f"REPLAY_ARGS={shlex.join(argv)}",
        "odoo",
        "odoo",
        "shell",
        "-d",
        "medilab",
        "--log-level=warn",
    ]
    return subprocess.run(
        command, cwd=ROOT, input=SHELL_CODE, text=True, check=False
    ).returncode


def main():
    argv = sys.argv[1:]
    if "--dry-run" in argv:
        return check_cases(argv)
    return replay(argv)


if __name__ == "__main__":
    sys.exit(main())
