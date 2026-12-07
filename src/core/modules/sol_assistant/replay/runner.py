"""Replays the cases against Bedrock in an Odoo shell on the demo database, as the people they name, and scores them.

Every cursor the turn opens is a test cursor on the shell's own transaction, so a case's commits are savepoints and the
case is rolled back after it: cases do not affect each other and the database keeps nothing. Run through
`task assistant:replay`, which starts the shell with the Bedrock key and passes the options in REPLAY_ARGS.
"""

import argparse
import json
import os
import shlex
import sys
import threading
import time
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

import odoo.modules.module
from odoo import api
from odoo.tests import TransactionCase, test_cursor

from . import cases as case_files
from .adapter import STAGES, TurnAdapter, operation_names
from .checks import failures, folded, merged, rules

# The tables a turn writes whatever it is asked, which do not count as a change of MediLab's records.
QUIET_TABLES = ("medilab_assistant_", "mail_", "bus_")
REPORT_DIR = Path("/opt/medilab/replay")


def say(line=""):
    """A line of the runner's own output; the shell logs only warnings."""
    sys.stdout.write(f"{line}\n")
    sys.stdout.flush()


class _Replay(TransactionCase):
    """Stands for the running test that a test cursor asks for; it is never run."""

    test_cursor_lock_timeout = 120

    def runTest(self):  # ruff: ignore[invalid-function-name]
        """Never run."""

    def assertCanOpenTestCursor(self):  # ruff: ignore[invalid-function-name]
        return True


@contextmanager
def test_mode(registry, cr):
    """Every cursor of the registry is a test cursor on `cr`, whose commits are savepoints, while the block runs."""
    lock = threading.RLock()
    previous = odoo.modules.module.current_test
    odoo.modules.module.current_test = _Replay()
    registry.cursor = lambda readonly=False: test_cursor.TestCursor(cr, lock, False)
    try:
        yield
    finally:
        del registry.cursor
        odoo.modules.module.current_test = previous


def table_writes(cr):
    """The rows each table of this transaction inserted, updated or deleted so far."""
    cr.execute(
        "SELECT relname, n_tup_ins + n_tup_upd + n_tup_del FROM pg_stat_xact_user_tables "
        "WHERE n_tup_ins + n_tup_upd + n_tup_del > 0"
    )
    return dict(cr.fetchall())


def changed_tables(before, after):
    return sorted(
        table for table, count in after.items() if count != before.get(table, 0) and not table.startswith(QUIET_TABLES)
    )


def person_env(env, login):
    user = env["res.users"].sudo().search([("login", "=", login)], limit=1)
    if not user:
        raise LookupError(f"there is no user {login}")
    return api.Environment(env.cr, user.id, dict(user.context_get()))


def answer_of(message, view):
    """The text and records the panel sends for a click on the open question."""
    question = view.questions[-1] if view and view.questions else None
    if question is None:
        raise LookupError(f"message {message.kind} {message.value!r} has no open question")
    records = question.get("records") or []
    if message.kind == "choose":
        if isinstance(message.value, int):
            chosen = records[message.value - 1] if message.value <= len(records) else None
        else:
            wanted = folded(message.value)
            chosen = next(
                (chip for chip in records if wanted in folded(chip.get("name") or chip.get("code") or "")),
                None,
            )
        if chosen is None:
            raise LookupError(f"the question offers no {message.value!r}")
        return chosen.get("name") or chosen.get("code"), [{"model": chosen["model"], "id": chosen["id"]}]
    if question.get("kind") == "yes_no" and message.value.casefold() in ("yes", "có") and records:
        record = records[0]
        return record.get("name") or record.get("code"), [{"model": record["model"], "id": record["id"]}]
    return message.value, []


def replay(env, adapter, case, declared, verbose):
    """One case: its messages in a fresh conversation of its person, each turn checked, then the whole case."""
    person = person_env(env, case.login)
    conversation_id = adapter.open(person, case.mode)
    env.cr.flush()
    views, failed, previous = [], [], None
    for index, message in enumerate(case.messages, start=1):
        before = table_writes(env.cr)
        after_id = adapter.last_message_id(person, conversation_id)
        if message.kind == "do_it":
            action_id = adapter.action_of(person, conversation_id, message.value)
            if action_id is None:
                failed.append(f"message {index}: no change of {message.value} to Do it")
                break
            events = adapter.do_it(person, conversation_id, action_id)
        elif message.kind == "say":
            events = adapter.send(person, conversation_id, message.value)
        else:
            try:
                text, references = answer_of(message, previous)
            except LookupError as error:
                failed.append(f"message {index}: {error}")
                break
            events = adapter.send(person, conversation_id, text, references)
        env.invalidate_all()
        view = adapter.view(person, conversation_id, events, after_id)
        view.changed_tables = changed_tables(before, table_writes(env.cr))
        if verbose:
            say(f"  [{case.id} {index}] {message.kind}: {message.value}")
            for line in adapter.conversation(events):
                say(f"    {line}")
        failed += [f"message {index}: {failure}" for failure in rules(view, declared)]
        failed += [f"message {index}: {failure}" for failure in failures(message.expect, view, declared)]
        views.append(view)
        previous = view
    whole = merged(views)
    tier = views[-1].tier if views else None
    failed += failures(case.expect, whole, declared, tier=tier)
    return list(dict.fromkeys(failed)), whole


def run_case(env, adapter, case, declared, verbose):
    """A case in a savepoint that is always rolled back, timed, with its result as the report keeps it."""
    started = time.monotonic()
    result = {"case": case.id, "area": case.area, "as": case.login, "mode": case.mode}
    missing = case.missing(declared)
    if missing:
        return {
            **result,
            "result": "pending",
            "failed": [f"no operation {pattern}" for pattern in missing],
            "seconds": 0.0,
            "tokens_in": 0,
            "tokens_out": 0,
        }
    savepoint = env.cr.savepoint()
    try:
        with test_mode(env.registry, env.cr):
            failed, whole = replay(env, adapter, case, declared, verbose)
        result.update(
            result="pass" if not failed else "fail",
            failed=failed,
            tokens_in=whole.tokens_in,
            tokens_out=whole.tokens_out,
            calls=whole.calls,
            tier=whole.tier,
        )
    except Exception as error:  # ruff: ignore[blind-except]
        result.update(result="error", failed=[f"{type(error).__name__}: {error}"], tokens_in=0, tokens_out=0)
    finally:
        savepoint.close(rollback=True)
        env.invalidate_all(flush=False)
    result["seconds"] = round(time.monotonic() - started, 1)
    return result


def table(results):
    """The score table and its total, without the text of any message."""
    rows = [("case", "result", "failed", "seconds", "in", "out")]
    for result in results:
        first, *more = result["failed"] or ["-"]
        rows.append(
            (
                result["case"],
                result["result"],
                first + (f" (+{len(more)})" if more else ""),
                f"{result['seconds']:.1f}",
                str(result["tokens_in"]),
                str(result["tokens_out"]),
            )
        )
    widths = [min(max(len(row[column]) for row in rows), 70) for column in range(len(rows[0]))]
    lines = ["  ".join(cell[:70].ljust(width) for cell, width in zip(row, widths)) for row in rows]
    lines.insert(1, "  ".join("-" * width for width in widths))
    counts = {
        state: sum(result["result"] == state for result in results) for state in ("pass", "fail", "error", "pending")
    }
    run = counts["pass"] + counts["fail"] + counts["error"]
    lines.append("")
    lines.append(
        f"Total: {counts['pass']} of {run} passed, {counts['fail']} failed, {counts['error']} errors, "
        f"{counts['pending']} pending; {sum(r['seconds'] for r in results):.0f} s; tokens in "
        f"{sum(r['tokens_in'] for r in results)}, out {sum(r['tokens_out'] for r in results)}."
    )
    return "\n".join(lines), counts


def options(argv):
    parser = argparse.ArgumentParser(prog="assistant:replay")
    parser.add_argument("--case", help="replay one case, by its id")
    parser.add_argument("--area", help="replay the cases of one area")
    parser.add_argument(
        "--model",
        action="append",
        default=[],
        metavar="[STAGE=]MODEL",
        help=f"the model of a stage ({', '.join(STAGES)}); without a stage, the default",
    )
    parser.add_argument("--dry-run", action="store_true", help="only check the case files")
    parser.add_argument("--verbose", action="store_true", help="show the conversation of each case")
    parser.add_argument("--output", help="the JSON report's file; by default a new file in the replay folder")
    return parser.parse_args(argv)


def models_of(values):
    models = {}
    for value in values:
        stage, _, model = value.rpartition("=")
        stage = stage or "default"
        if stage not in STAGES:
            raise SystemExit(f"The turn has no stage {stage}; it has {', '.join(STAGES)}.")
        models[stage] = model
    return models


def main(env, argv=None):
    """Replay the cases the options choose and write the report; never commits."""
    args = options(shlex.split(os.environ.get("REPLAY_ARGS", "")) if argv is None else argv)
    chosen = case_files.load(case_id=args.case, area=args.area)
    declared = operation_names()
    if args.dry_run:
        pending = sum(bool(case.missing(declared)) for case in chosen)
        say(f"{len(chosen)} cases are valid; {pending} are pending until their operations exist.")
        return
    adapter = TurnAdapter(env.registry, models_of(args.model))
    results = []
    try:
        for case in chosen:
            results.append(run_case(env, adapter, case, declared, args.verbose))
            say(f"{case.id}: {results[-1]['result']}")
    finally:
        env.cr.rollback()
    shown, counts = table(results)
    say()
    say(shown)
    output = Path(args.output) if args.output else REPORT_DIR / f"replay-{datetime.now():%Y%m%d-%H%M%S}.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        json.dumps({"models": adapter.models, "counts": counts, "results": results}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    say(f"Report: {output.name}")
