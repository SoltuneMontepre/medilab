"""Own the temporary databases and filestore directory used by task test:core.

Usage: core_test_guard.py prepare|restore|save|clone|clean|forget
TEST_DB and SHARD_NUMBERS come from the Taskfile. An interrupted run leaves its
marker and refuses a new run until its resources have been reviewed.

restore and save keep one installed copy of the test database and its filestore between
runs, for task test:core REUSE=true. restore exits 3 when no copy matches the modules'
current sources; MODULES names the installed modules. forget removes the copy.
"""

import hashlib
import json
import os
import re
import subprocess
import sys

from demo_bootstrap import ROOT
from local_compose import _resolve
from local_private_paths import LocalPrivatePathError, ensure_local_directory

MARKERS = ROOT / ".local/core-test-runs"
NO_COPY = 3
MODULES_DIR = ROOT / "src/core/modules"
# What an install depends on besides the modules' own files.
INSTALL_INPUTS = (
    "src/core/config/odoo.conf",
    "src/core/pyproject.toml",
    "src/core/uv.lock",
    "tools/dockerfiles/prod.dockerfile",
    "tools/scripts/demo_bootstrap_accounting.py",
    "tools/scripts/demo_bootstrap_set_country.py",
    "tools/scripts/test_core_common.sh",
    "tools/scripts/test_core_install.sh",
)
# Files of a module that an install does not read.
IGNORED_DIRECTORIES = {"tests", "__pycache__"}
IGNORED_SUFFIXES = {".md", ".pot", ".pyc"}
COPY_IDENTITY = ("database", "directory", "owner", "project", "worktree")


class CoreTestError(RuntimeError):
    pass


def _database_names(database, app_database, shard_numbers):
    if not re.fullmatch(r"[a-z][a-z0-9_]{0,48}", database):
        raise CoreTestError("TEST_DB must be a PostgreSQL-safe lowercase name.")
    shards = shard_numbers.split()
    if not shards or any(
        not re.fullmatch(r"[1-9]\d?", shard, re.ASCII) for shard in shards
    ):
        raise CoreTestError("SHARD_NUMBERS must contain positive shard numbers.")
    if len(shards) != len(set(shards)):
        raise CoreTestError("SHARD_NUMBERS contains a duplicate shard.")
    names = (database, *(f"{database}_{shard}" for shard in shards))
    if app_database in names or database in {"postgres", "template0", "template1"}:
        raise CoreTestError(
            "TEST_DB cannot name the application database or a system database."
        )
    if any(len(name) > 63 for name in names):
        raise CoreTestError(
            "A test database name exceeds PostgreSQL's identifier limit."
        )
    return names


def _run_directory(database):
    return f"/var/lib/odoo/{database}-run"


def _compose(context, *arguments):
    project, _marker, files, environment = context
    return subprocess.run(
        ["docker", "compose", "-p", project, *files, *arguments],
        env=environment,
        capture_output=True,
        text=True,
        check=False,
    )


def _database_exists(context, database):
    user = context[3].get("MEDILAB_DB_USER", "root")
    result = _compose(
        context,
        "exec",
        "-T",
        "postgres",
        "psql",
        "-U",
        user,
        "-d",
        "postgres",
        "-Atqc",
        f"SELECT 1 FROM pg_database WHERE datname = '{database}'",
    )
    if result.returncode:
        raise CoreTestError(
            "Could not inspect PostgreSQL test databases; refusing test setup."
        )
    return result.stdout.strip() == "1"


def _run_directory_exists(context, directory):
    result = _compose(
        context,
        "run",
        "--rm",
        "--no-deps",
        "-T",
        "--entrypoint",
        "/usr/bin/test",
        "odoo",
        "-e",
        directory,
    )
    if result.returncode not in (0, 1):
        raise CoreTestError(
            "Could not inspect the Odoo test directory; refusing test setup."
        )
    return result.returncode == 0


def _selection():
    context = _resolve("exec")
    database = os.environ.get("TEST_DB", "")
    names = _database_names(
        database,
        context[3].get("MEDILAB_DB_NAME", "medilab"),
        os.environ.get("SHARD_NUMBERS", ""),
    )
    if os.environ.get("TEST_RUN_DIR") != _run_directory(database):
        raise CoreTestError("TEST_RUN_DIR does not match the selected test database.")
    project, marker, _files, _environment = context
    if not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,62}", project):
        raise CoreTestError("The selected Compose project has an unsafe name.")
    path = MARKERS / f"{project}-{database}.json"
    state = {
        "database": database,
        "names": names,
        "owner": marker.get("owner") if marker else None,
        "project": project,
        "run_directory": _run_directory(database),
        "worktree": str(ROOT),
    }
    return context, path, state


def _require_marker(path, expected):
    try:
        saved = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise CoreTestError("No readable test-run ownership marker exists.") from error
    if saved != {**expected, "names": list(expected["names"])}:
        raise CoreTestError(
            "Test-run ownership differs from the current Compose selection."
        )


def prepare():
    context, path, state = _selection()
    if path.exists():
        raise CoreTestError(
            "A test-run marker already exists; review it before starting another run."
        )
    for database in state["names"]:
        if _database_exists(context, database):
            raise CoreTestError(
                f"Test database {database!r} already exists; refusing to overwrite it."
            )
    if _run_directory_exists(context, state["run_directory"]):
        raise CoreTestError(
            "The Odoo test directory already exists; refusing to overwrite it."
        )
    try:
        ensure_local_directory(ROOT, path.parent)
    except LocalPrivatePathError as error:
        raise CoreTestError(str(error)) from None
    with path.open("x", encoding="utf-8") as output:
        json.dump(state, output, indent=2, sort_keys=True)
        output.write("\n")


def clone():
    context, path, state = _selection()
    _require_marker(path, state)
    if not _database_exists(context, state["database"]):
        raise CoreTestError(
            "The installed test database is missing; refusing to clone shards."
        )
    user = context[3].get("MEDILAB_DB_USER", "root")
    for database in state["names"][1:]:
        if _database_exists(context, database):
            raise CoreTestError(f"Test shard database {database!r} already exists.")
        result = _compose(
            context,
            "exec",
            "-T",
            "postgres",
            "createdb",
            "-U",
            user,
            "-T",
            state["database"],
            database,
        )
        if result.returncode:
            raise CoreTestError(f"Could not create test shard database {database!r}.")


def clean():
    context, path, state = _selection()
    _require_marker(path, state)
    user = context[3].get("MEDILAB_DB_USER", "root")
    for database in reversed(state["names"]):
        result = _compose(
            context,
            "exec",
            "-T",
            "postgres",
            "dropdb",
            "-U",
            user,
            "--if-exists",
            database,
        )
        if result.returncode:
            raise CoreTestError(
                f"Could not remove owned test database {database!r}; marker retained."
            )
    result = _compose(
        context,
        "run",
        "--rm",
        "--no-deps",
        "-T",
        "--user",
        "root",
        "--entrypoint",
        "rm",
        "odoo",
        "-rf",
        state["run_directory"],
    )
    if result.returncode:
        raise CoreTestError(
            "Could not remove the owned Odoo test directory; marker retained."
        )
    path.unlink()


def install_key(modules):
    """Identify what an install of the modules reads: their files outside tests and the install's own inputs."""
    digest = hashlib.sha256(modules.encode())
    files = [ROOT / relative for relative in INSTALL_INPUTS]
    files += [
        path
        for module in modules.split(",")
        for path in (MODULES_DIR / module).rglob("*")
        if path.is_file()
        and path.suffix not in IGNORED_SUFFIXES
        and not IGNORED_DIRECTORIES.intersection(path.relative_to(MODULES_DIR).parts)
    ]
    for path in sorted(files):
        digest.update(path.relative_to(ROOT).as_posix().encode())
        digest.update(b"\0")
        digest.update(path.read_bytes())
        digest.update(b"\0")
    return digest.hexdigest()


def _copy(state):
    database = f"{state['database']}_cache"
    if len(database) > 63:
        raise CoreTestError(
            "The name of the installed copy exceeds PostgreSQL's identifier limit."
        )
    return {
        "database": database,
        "directory": f"/var/lib/odoo/{state['database']}-cache",
        "key": install_key(os.environ.get("MODULES", "")),
        "owner": state["owner"],
        "project": state["project"],
        "worktree": state["worktree"],
    }


def _copy_marker(state):
    return MARKERS / f"{state['project']}-{state['database']}-cache.json"


def _saved_copy(path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
    except (OSError, json.JSONDecodeError) as error:
        raise CoreTestError(
            "The marker of the installed copy is unreadable; review it."
        ) from error


def _odoo_shell(context, script, *arguments):
    return _compose(
        context,
        "run",
        "--rm",
        "--no-deps",
        "-T",
        "--user",
        "root",
        "--entrypoint",
        "bash",
        "odoo",
        "-ec",
        script,
        "bash",
        *arguments,
    )


def _createdb(context, template, database):
    user = context[3].get("MEDILAB_DB_USER", "root")
    return _compose(
        context,
        "exec",
        "-T",
        "postgres",
        "createdb",
        "-U",
        user,
        "-T",
        template,
        database,
    )


def _remove_copy(context, path, copy, saved):
    """Remove the installed copy this checkout saved; a copy without its marker is never touched."""
    if saved is None:
        if _database_exists(context, copy["database"]):
            raise CoreTestError(
                f"Database {copy['database']!r} exists without a marker; review it before reusing installs."
            )
        return
    if any(saved.get(name) != copy[name] for name in COPY_IDENTITY):
        raise CoreTestError(
            "The installed copy belongs to another Compose selection; review its marker."
        )
    user = context[3].get("MEDILAB_DB_USER", "root")
    dropped = _compose(
        context,
        "exec",
        "-T",
        "postgres",
        "dropdb",
        "-U",
        user,
        "--if-exists",
        copy["database"],
    )
    removed = _odoo_shell(context, 'rm -rf "$1"', copy["directory"])
    if dropped.returncode or removed.returncode:
        raise CoreTestError("Could not remove the installed copy; marker retained.")
    path.unlink()


def restore():
    """Start the run from the installed copy, or exit with NO_COPY when none matches the current sources."""
    context, path, state = _selection()
    _require_marker(path, state)
    copy, copy_path = _copy(state), _copy_marker(state)
    saved = _saved_copy(copy_path)
    if saved != copy or not _database_exists(context, copy["database"]):
        _remove_copy(context, copy_path, copy, saved)
        raise SystemExit(NO_COPY)
    if _createdb(context, copy["database"], state["database"]).returncode:
        raise CoreTestError(
            "Could not create the test database from the installed copy."
        )
    copied = _odoo_shell(
        context,
        'cp -a "$1/." "$2/" && install -d -o odoo -g odoo "$2/coverage" "$2/status"',
        copy["directory"],
        state["run_directory"],
    )
    if copied.returncode:
        raise CoreTestError("Could not copy the filestore of the installed copy.")


def save():
    """Keep the freshly installed test database and its filestore as the installed copy."""
    context, path, state = _selection()
    _require_marker(path, state)
    copy, copy_path = _copy(state), _copy_marker(state)
    _remove_copy(context, copy_path, copy, _saved_copy(copy_path))
    with copy_path.open("x", encoding="utf-8") as output:
        json.dump(copy, output, indent=2, sort_keys=True)
        output.write("\n")
    created = _createdb(context, state["database"], copy["database"])
    copied = _odoo_shell(
        context,
        'mkdir -p "$2" && cp -a "$1/data" "$2/data"',
        state["run_directory"],
        copy["directory"],
    )
    if created.returncode or copied.returncode:
        _remove_copy(context, copy_path, copy, copy)
        raise CoreTestError("Could not save the installed copy.")


def forget():
    context, _path, state = _selection()
    copy, copy_path = _copy(state), _copy_marker(state)
    _remove_copy(context, copy_path, copy, _saved_copy(copy_path))


def main():
    commands = {
        "prepare": prepare,
        "restore": restore,
        "save": save,
        "clone": clone,
        "clean": clean,
        "forget": forget,
    }
    if len(sys.argv) != 2 or sys.argv[1] not in commands:
        raise SystemExit(
            "Usage: core_test_guard.py prepare|restore|save|clone|clean|forget"
        )
    try:
        commands[sys.argv[1]]()
    except (CoreTestError, OSError, ValueError) as error:
        print(str(error), file=sys.stderr)
        raise SystemExit(1) from error


if __name__ == "__main__":
    main()
