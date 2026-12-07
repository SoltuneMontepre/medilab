"""The builders of a change's summary, as the panel shows it on a card before the person decides. They are pure:
they take plain values and return plain values."""

SUMMARY_FIELDS = "fields"
SUMMARY_SCHEDULE = "schedule"
LINE_STATES = ("added", "changed", "removed")
MOVE_STATES = ("safe", "at_risk", "conflict")


def change(field, before, after):
    """One changed value, as text.

    change("Deadline", "", "tomorrow at 10:00")  # {"field": "Deadline", "before": "", "after": "tomorrow at 10:00"}
    """
    return {"field": field, "before": before or "", "after": after or ""}


def fields(document, changes):
    """The values a change sets on a document, each with its value before; `document` is its model, id and name, or
    None for a new record. A change given as nothing, such as a value that does not change, is left out.

    fields({"model": "medilab.task", "id": 7, "name": "Call the customer"}, [change("Note", "", "Ask for Hoa")])
    # {"kind": "fields", "document": {...}, "changes": [{"field": "Note", "before": "", "after": "Ask for Hoa"}]}
    """
    return {"kind": SUMMARY_FIELDS, "document": document, "changes": [item for item in changes if item]}


def lines(document, lines, changes=()):
    """A change to a document and to its lines, such as an order's: each line with whether it is added, changed or
    removed, its label and its own changed values.

    lines(order, [{"state": "added", "label": "Lead (Pb)", "changes": [change("Quantity", "", "2")]}])
    # {"kind": "fields", "document": order, "changes": [], "lines": [{"state": "added", "label": "Lead (Pb)", ...}]}
    """
    shown = []
    for line in lines:
        if line["state"] not in LINE_STATES:
            raise ValueError(f"A summary's line is {line['state']!r}, not added, changed or removed.")
        shown.append(
            {
                "state": line["state"],
                "label": line["label"],
                "changes": [item for item in line.get("changes", ()) if item],
            }
        )
    return {**fields(document, changes), "lines": shown}


def with_warnings(summary, warnings):
    """The summary with what the person should know before deciding; a warning with `acknowledge` asks for a tick
    before Do it. A warning given as text asks for none. Warnings the summary already has are kept.

    with_warnings(summary, ["The slot ends after the due date.", {"text": "Two bookings move.", "acknowledge": True}])
    # {..., "warnings": [{"text": "The slot ends after the due date.", "acknowledge": False},
    #                    {"text": "Two bookings move.", "acknowledge": True}]}
    """
    added = [
        {"text": item, "acknowledge": False}
        if isinstance(item, str)
        else {"text": item["text"], "acknowledge": bool(item.get("acknowledge"))}
        for item in warnings
        if item
    ]
    return {**summary, "warnings": [*summary.get("warnings", ()), *added]}


def schedule(document, moves, counts):
    """A change to the schedule: each booking that moves with its machine, its slot before and after and whether the
    move is safe, at risk of its due date or in conflict with a pinned booking, and the counts the screen shows. A
    slot is its start and end, or None when the booking has none.

    schedule(revision, [{"record": {"model": "medilab.machine.booking", "id": 94, "name": "PTN.26.12.0111: Malathion"},
                         "machine": "Gas chromatograph 3",
                         "from": {"start": "2026-12-08T08:00+07:00", "end": "2026-12-08T12:00+07:00"},
                         "to": {"start": "2026-12-08T12:00+07:00", "end": "2026-12-08T16:00+07:00"},
                         "state": "safe"}], {"shifted": 1})
    # {"kind": "schedule", "document": revision, "moves": [...], "counts": {"shifted": 1}}
    """
    shown = []
    for move in moves:
        if move["state"] not in MOVE_STATES:
            raise ValueError(f"A move of a schedule is {move['state']!r}, not safe, at_risk or conflict.")
        shown.append(
            {
                "record": move["record"],
                "machine": move.get("machine") or "",
                "from": slot(move.get("from")),
                "to": slot(move.get("to")),
                "state": move["state"],
            }
        )
    return {"kind": SUMMARY_SCHEDULE, "document": document, "moves": shown, "counts": dict(counts)}


def slot(value):
    """A slot as its start and end; None for a booking without one."""
    if not value or not value.get("start"):
        return None
    return {"start": value["start"], "end": value.get("end") or None}


def unacknowledged(summary, ticks):
    """The warnings of the summary that ask for a tick and have none; `ticks` are the positions, from 0, of the
    warnings the person ticked. Do it waits while the list is not empty.

    unacknowledged({"warnings": [{"text": "Two bookings move.", "acknowledge": True}]}, [])
    # [{"text": "Two bookings move.", "acknowledge": True}]
    """
    ticked = set(ticks or ())
    return [
        warning
        for position, warning in enumerate(summary.get("warnings", ()))
        if warning["acknowledge"] and position not in ticked
    ]
