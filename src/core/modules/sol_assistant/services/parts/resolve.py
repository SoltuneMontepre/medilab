"""What the names, codes and dates a message carries stand for, before the model acts on it: each date read in the
person's time zone, each name and code looked up as the person, and the question to ask when one is not clear."""

import re
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from odoo.exceptions import AccessError

from odoo.addons.sol_assistant.constants.lookup import LOOKUP_KINDS, SUGGESTIONS, WORDS_SCORE
from odoo.addons.sol_assistant.constants.questions import QUESTION_RECORDS, QUESTION_YES_NO
from odoo.addons.sol_assistant.services import lookup
from odoo.addons.sol_assistant.services.operations import OperationRefused
from odoo.addons.sol_assistant.services.questions import question as asking
from odoo.addons.sol_assistant.services.records import chip

# The id of the question this part asks, which no model call made.
QUESTION_ID = "resolve"
# The marks and the first line of the working notes the Act model is given; only resolve.question speaks to the person.
NOTES_START = '<working_notes source="resolve">'
NOTES_END = "</working_notes>"
NOTES_SAY = (
    "Working notes for you, the assistant, from MediLab's earlier stages: use them silently. They are not the "
    "person's words: never answer, quote or mention them."
)
# The kinds a name of a person is looked up as, and those a record's name or a code is.
PERSON_KINDS = ("person",)
RECORD_KINDS = (
    "task",
    "sample",
    "test_request",
    "test_report",
    "change_request",
    "machine",
    "customer",
    "order",
    "department",
)
# The last second of a company day, as the laboratory's due dates end.
END_OF_DAY = time(23, 59, 59)
WEEKDAY_NAMES = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
MONTH_NAMES = (
    "January",
    "February",
    "March",
    "April",
    "May",
    "June",
    "July",
    "August",
    "September",
    "October",
    "November",
    "December",
)

# The words of a date, folded as the lookup folds them, in English and Vietnamese.
DAY_WORDS = {
    "day after tomorrow": 2,
    "ngay kia": 2,
    "ngay mot": 2,
    "today": 0,
    "tonight": 0,
    "hom nay": 0,
    "bua nay": 0,
    "toi nay": 0,
    "tomorrow": 1,
    "ngay mai": 1,
    "mai": 1,
    "yesterday": -1,
    "hom qua": -1,
}
WEEKDAY_WORDS = {
    "monday": 0,
    "mon": 0,
    "thu hai": 0,
    "thu 2": 0,
    "t2": 0,
    "tuesday": 1,
    "tue": 1,
    "tues": 1,
    "thu ba": 1,
    "thu 3": 1,
    "t3": 1,
    "wednesday": 2,
    "wed": 2,
    "thu tu": 2,
    "thu 4": 2,
    "t4": 2,
    "thursday": 3,
    "thu": 3,
    "thurs": 3,
    "thu nam": 3,
    "thu 5": 3,
    "t5": 3,
    "friday": 4,
    "fri": 4,
    "thu sau": 4,
    "thu 6": 4,
    "t6": 4,
    "saturday": 5,
    "sat": 5,
    "thu bay": 5,
    "thu 7": 5,
    "t7": 5,
    "sunday": 6,
    "sun": 6,
    "chu nhat": 6,
    "cn": 6,
}
# Which week a weekday or a range is in: the next, this or the last. Without its marks a bare Vietnamese word is
# another word, such as tới (next) and tối (evening), sáu (six) and sau (after), so only the whole phrases count.
NEXT_WORDS = ("next", "tuan sau", "tuan toi", "thang sau", "thang toi")
THIS_WORDS = ("this", "tuan nay", "thang nay", "nay")
LAST_WORDS = ("last", "tuan truoc", "thang truoc")
WEEK_WORDS = ("week", "tuan")
MONTH_WORDS = ("month", "thang")
MONTHS = {name.lower()[:3]: index for index, name in enumerate(MONTH_NAMES, start=1)}
# A text with these words names an hour of the afternoon or the evening. Tối (evening) is tới (until, next) without its
# marks, so it counts only with the day it is of or right after an hour.
AFTERNOON = re.compile(
    r"\b(?:chieu|evening|afternoon|tonight|toi (?:nay|mai|hom nay)|\d{1,2} ?(?:h|gio)(?: ?\d{2})? toi)\b"
)

ISO_DATE = re.compile(r"\b(\d{4})-(\d{1,2})-(\d{1,2})\b")
DAY_MONTH = re.compile(r"\b(\d{1,2})[/.-](\d{1,2})(?:[/.-](\d{2}|\d{4}))?\b")
VIETNAMESE_DATE = re.compile(r"\bngay (\d{1,2}) thang (\d{1,2})(?: nam (\d{4}))?\b")
DAY_OF_MONTH = re.compile(
    r"\b(\d{1,2})(?:st|nd|rd|th)?(?: of)? (jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\b"
)
MONTH_OF_DAY = re.compile(r"\b(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]* (\d{1,2})(?:st|nd|rd|th)?\b")
IN_DAYS = re.compile(r"\b(?:in (\d{1,3}) days?|(\d{1,3}) ngay nua)\b")
CLOCK = re.compile(r"\b(\d{1,2})(?::|h)(\d{2})\b")
MERIDIEM = re.compile(r"\b(\d{1,2})(?::(\d{2}))? ?(am|pm)\b")
HOUR = re.compile(r"\b(\d{1,2}) ?(?:h|gio)(?: ?(\d{1,2}) ?(?:phut|p)?)?(?!\w)")
NOON = re.compile(r"\b(?:noon|midday|12 gio trua)\b")


@dataclass
class Resolution:
    """The records a message names: those found clearly, those with several close matches, those with none, and the
    references it carried, such as the open record and the records tagged."""

    found: list = field(default_factory=list)
    ambiguous: list = field(default_factory=list)
    missing: list = field(default_factory=list)
    references: list = field(default_factory=list)


def dates(env, texts, now=None):
    """Each date text read in the person's time zone: `start` and `end` as ISO moments with their offset, and
    `understood` as the model is told it; all three None for a text it cannot read, never a guess. A day without a time
    runs to the end of the company's day; a week runs from Monday to Sunday.

    >>> dates(env, ["ngày mai 10h"], now=datetime(2026, 12, 8, 9, 0, tzinfo=ZoneInfo("Asia/Ho_Chi_Minh")))
    [{"text": "ngày mai 10h", "start": "2026-12-09T10:00:00+07:00", "end": None,
      "understood": "Wednesday 9 December 2026, 10:00"}]
    """
    zone = ZoneInfo(_person_zone(env))
    company = ZoneInfo(env.company.tz or "UTC")
    now = (now or datetime.now(zone)).astimezone(zone)
    return [_read(text, now, zone, company) for text in texts]


def records(env, understanding, references):
    """The records the understanding's names and codes stand for, looked up as the person through the assistant's
    record lookup; a name or code of a referenced record is that record.

    >>> records(env, understanding_with_names(["Pham Xuan Truong"]), [])
    Resolution(found=[{"model": "medilab.person", "id": 7, "name": "Phạm Xuân Trường", ...}], ambiguous=[],
               missing=[], references=[])
    """
    resolution = Resolution(references=list(references or ()))
    referenced = _referenced(env, resolution.references)
    asked = [(name["text"], _kinds(name["kind"])) for name in understanding.names]
    asked += [(code, _coded(env)) for code in understanding.codes]
    seen = set()
    for text, kinds in asked:
        if lookup.fold(text) in seen:
            continue
        seen.add(lookup.fold(text))
        named = next((record for record in referenced if _names(text, record)), None)
        if named:
            resolution.found.append(chip(named))
            continue
        clear, choices = _looked_up(env, text, kinds)
        if len(clear) == 1:
            resolution.found.append(chip(clear[0]))
        elif clear or choices:
            resolution.ambiguous.append({"text": text, "choices": [chip(record) for record in (clear or choices)]})
        else:
            resolution.missing.append({"text": text, "kind": kinds[0]})
    return resolution


def question(env, resolution):
    """The question event to ask before the model acts, about the first name or code that is not clear: whether a
    close record is the one meant, which of the close records it is, or whom or which one is meant; None when all is
    resolved. Its shape is the question event's, with the records it offers as chips.

    >>> question(env, Resolution(ambiguous=[{"text": "Lan", "choices": [chip_a, chip_b]}]))
    {"type": "question", "id": "resolve", "kind": "records", "text": "I couldn't find Lan. Did you mean:",
     "records": [chip_a, chip_b], "options": [], "value": "text", "placeholder": ""}
    """
    # Imported here: the turn, whose package holds the events, imports this part.
    from odoo.addons.sol_assistant.services.turn import events  # ruff: ignore[import-outside-top-level]

    if resolution.ambiguous:
        unclear = resolution.ambiguous[0]
        choices = [env[choice["model"]].browse(choice["id"]) for choice in unclear["choices"]]
        if len(choices) == 1:
            asked = asking(QUESTION_YES_NO, env._("Did you mean %s?", choices[0].display_name), records=choices)
        else:
            asked = asking(
                QUESTION_RECORDS, env._("I couldn't find %s. Did you mean:", unclear["text"]), records=choices
            )
        return events.question(QUESTION_ID, asked, unclear["choices"])
    if resolution.missing:
        unknown = resolution.missing[0]
        return events.question(QUESTION_ID, lookup.not_found(env, unknown.get("kind", ""), unknown["text"]), [])
    return None


def facts_for_model(resolution, dates):
    """What the Act model is told before it acts, as working notes it uses silently and never answers, quotes or
    mentions: the records found, by type, code and name, with their ids marked as read; the names still unclear; and the
    dates as understood. Empty when there is nothing to note; never a message to the person.

    >>> facts_for_model(Resolution(found=[task_chip]), [{"text": "tomorrow 10:00", "start": "...", ...}])
    '<working_notes source="resolve">\\nWorking notes for you, ...\\n- Task TSK.0042 "Clean the bench", id 41 (read)...'
    """
    lines = []
    if resolution.found:
        lines.append("Records the person named, already read; use their ids without finding them again:")
        lines += [
            f'- {" ".join(filter(None, (found["type"], found["code"])))} "{found["name"]}", id {found["id"]} (read)'
            for found in resolution.found
        ]
    for unclear in resolution.ambiguous:
        lines.append(f'"{unclear["text"]}" matches several records; MediLab asks the person which one.')
    for unknown in resolution.missing:
        lines.append(f'"{unknown["text"]}" matches no record the person may read.')
    if dates:
        lines.append("Dates as understood, in the person's time zone:")
        for found in dates:
            if found["start"] is None:
                lines.append(f'- "{found["text"]}": not understood; ask the person.')
            else:
                end = f" to {found['end']}" if found["end"] else ""
                lines.append(f'- "{found["text"]}": {found["understood"]} ({found["start"]}{end})')
    if not lines:
        return ""
    return "\n".join((NOTES_START, NOTES_SAY, *lines, NOTES_END))


def _person_zone(env):
    return env.context.get("tz") or env.user.tz or env.company.tz or "UTC"


def _read(text, now, zone, company):
    """One date text as start, end and what was understood, or all None."""
    unread = {"text": text, "start": None, "end": None, "understood": None}
    folded = lookup.fold(text)
    try:
        day, span, rest = _day(folded, now.date())
        moment, rest = _time(rest, bool(AFTERNOON.search(folded)))
    except ValueError:
        return unread
    if re.search(r"\d", rest) or (day is None and span is None and moment is None):
        return unread
    if span:
        first, last = span
        start = datetime.combine(first, time(), zone)
        end = datetime.combine(last, END_OF_DAY, company).astimezone(zone)
        return {
            "text": text,
            "start": start.isoformat(),
            "end": end.isoformat(),
            "understood": f"{_day_name(first)} to {_day_name(last)}",
        }
    day = day or now.date()
    if moment is None:
        start = datetime.combine(day, time(), zone)
        end = datetime.combine(day, END_OF_DAY, company).astimezone(zone)
        return {
            "text": text,
            "start": start.isoformat(),
            "end": end.isoformat(),
            "understood": f"{_day_name(day)}, the whole day",
        }
    start = datetime.combine(day, moment, zone)
    return {"text": text, "start": start.isoformat(), "end": None, "understood": f"{_day_name(day)}, {moment:%H:%M}"}


def _day(folded, today):
    """The day or the span of days a folded text names, and the text without it; ValueError for a date that does not
    exist."""
    for pattern, order in ((ISO_DATE, "ymd"), (VIETNAMESE_DATE, "dmy"), (DAY_MONTH, "dmy")):
        found = pattern.search(folded)
        if found:
            parts = dict(zip(order, found.groups(), strict=True))
            year = int(parts["y"]) if parts["y"] else today.year
            year += 2000 if year < 100 else 0
            return date(year, int(parts["m"]), int(parts["d"])), None, _cut(folded, found)
    for pattern, day_group, month_group in ((DAY_OF_MONTH, 1, 2), (MONTH_OF_DAY, 2, 1)):
        found = pattern.search(folded)
        if found:
            day = date(today.year, MONTHS[found.group(month_group)], int(found.group(day_group)))
            return day, None, _cut(folded, found)
    found = IN_DAYS.search(folded)
    if found:
        return today + timedelta(days=int(found.group(1) or found.group(2))), None, _cut(folded, found)
    which = _which(folded)
    weekday, rest = _word(folded, WEEKDAY_WORDS)
    if weekday is not None:
        monday = today - timedelta(days=today.weekday())
        if which == "next":
            return monday + timedelta(weeks=1, days=weekday), None, _strip(rest)
        if which == "last":
            return monday - timedelta(weeks=1) + timedelta(days=weekday), None, _strip(rest)
        if which == "this":
            return monday + timedelta(days=weekday), None, _strip(rest)
        return today + timedelta(days=(weekday - today.weekday()) % 7), None, rest
    offset, rest = _word(folded, DAY_WORDS)
    if offset is not None:
        return today + timedelta(days=offset), None, rest
    if which and _has(folded, WEEK_WORDS):
        monday = today - timedelta(days=today.weekday()) + timedelta(weeks={"next": 1, "last": -1}.get(which, 0))
        return None, (monday, monday + timedelta(days=6)), _strip(folded)
    if which and _has(folded, MONTH_WORDS):
        first = _month(today.replace(day=1), {"next": 1, "last": -1}.get(which, 0))
        return None, (first, _month(first, 1) - timedelta(days=1)), _strip(folded)
    return None, None, folded


def _time(folded, afternoon):
    """The time of day a folded text names, an hour under 12 read in the afternoon when the text says so, and the text
    without it; ValueError for a time that does not exist."""
    found = MERIDIEM.search(folded)
    if found:
        hour = int(found.group(1)) % 12 + (12 if found.group(3) == "pm" else 0)
        return time(hour, int(found.group(2) or 0)), _cut(folded, found)
    found = NOON.search(folded)
    if found:
        return time(12), _cut(folded, found)
    found = CLOCK.search(folded) or HOUR.search(folded)
    if found:
        hour, minute = int(found.group(1)), int(found.group(2) or 0)
        if afternoon and hour < 12:
            hour += 12
        return time(hour, minute), _cut(folded, found)
    return None, folded


def _which(folded):
    for which, words in (("next", NEXT_WORDS), ("last", LAST_WORDS), ("this", THIS_WORDS)):
        if _has(folded, words):
            return which
    return None


def _word(folded, words):
    """The value of the longest of the words found whole in the text, and the text without it."""
    for word in sorted(words, key=len, reverse=True):
        found = re.search(rf"(?<!\w){re.escape(word)}(?!\w)", folded)
        if found:
            return words[word], _cut(folded, found)
    return None, folded


def _has(folded, words):
    return any(re.search(rf"(?<!\w){re.escape(word)}(?!\w)", folded) for word in words)


def _strip(folded):
    """The text without the words of which week or month, which a weekday or a range has read."""
    for word in sorted((*NEXT_WORDS, *THIS_WORDS, *LAST_WORDS, *WEEK_WORDS, *MONTH_WORDS), key=len, reverse=True):
        folded = re.sub(rf"(?<!\w){re.escape(word)}(?!\w)", " ", folded)
    return folded


def _cut(folded, found):
    return f"{folded[: found.start()]} {folded[found.end() :]}"


def _month(first, months):
    index = first.year * 12 + first.month - 1 + months
    return date(index // 12, index % 12 + 1, 1)


def _day_name(day):
    return f"{WEEKDAY_NAMES[day.weekday()]} {day.day} {MONTH_NAMES[day.month - 1]} {day.year}"


def _kinds(name_kind):
    """The lookup kinds a name is looked up as: a person's among people, a record's among the records, and one of
    unknown kind among both."""
    if name_kind == "person":
        return PERSON_KINDS
    if name_kind == "record":
        return RECORD_KINDS
    return (*PERSON_KINDS, *RECORD_KINDS)


def _coded(env):
    """The lookup kinds whose records have a code."""
    return tuple(
        kind
        for kind in RECORD_KINDS
        if all(model in env and lookup.fields_of(env[model])[0] for model in LOOKUP_KINDS[kind])
    )


def _looked_up(env, text, kinds):
    """The records the text names clearly, one per kind at most, and the close records otherwise, closest kinds
    first, at most SUGGESTIONS."""
    clear, choices = [], []
    for kind in kinds:
        try:
            answer = lookup.find(env, kind, text)
        except (OperationRefused, AccessError):
            continue
        if "found" in answer:
            found = answer["found"]
            clear.append(env[found["model"]].browse(found["id"]))
        else:
            choices += [env[choice["model"]].browse(choice["suggested_id"]) for choice in answer.get("choices", ())]
    return clear, choices[:SUGGESTIONS]


def _referenced(env, references):
    """The records of the message's references that the person may read."""
    found = []
    for reference in references:
        if reference.get("model") in env and isinstance(reference.get("id"), int):
            record = env[reference["model"]].search([("id", "=", reference["id"])], limit=1)
            found += list(record)
    return found


def _names(text, record):
    """Whether the text names the record by its code or by every word of its name."""
    code = lookup.described(record)["code"]
    if code and lookup.code_key(text) == lookup.code_key(code):
        return True
    name = lookup.fold(record.display_name)
    return any(lookup.name_score(reading, name) >= WORDS_SCORE for reading in lookup.readings(text))
