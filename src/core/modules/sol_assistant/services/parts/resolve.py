"""What the names, codes and dates a message carries stand for, before the model acts on it: each date read in the
person's time zone, each name and code looked up as the person, and the question to ask when one is not clear."""

import re
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from odoo.exceptions import AccessError

from odoo.addons.sol_assistant.constants.lookup import LOOKUP_KINDS, SUGGESTIONS, WORDS_SCORE
from odoo.addons.sol_assistant.constants.questions import QUESTION_OPTIONS, QUESTION_RECORDS, QUESTION_YES_NO
from odoo.addons.sol_assistant.services import lookup
from odoo.addons.sol_assistant.services.operations import OperationRefused
from odoo.addons.sol_assistant.services.parts import amounts
from odoo.addons.sol_assistant.services.parts import known as known_records
from odoo.addons.sol_assistant.services.questions import question as asking
from odoo.addons.sol_assistant.services.records import chip
from odoo.addons.sol_laboratory.constants.models import MODEL_SAMPLE_TEST

# The id of the question this part asks, which no model call made.
QUESTION_ID = "resolve"
# The marks and the first line of the working notes the Act model is given; only resolve.question speaks to the person.
NOTES_START = '<working_notes source="resolve">'
NOTES_END = "</working_notes>"
NOTES_SAY = (
    "Working notes for you, the assistant, from MediLab's earlier stages: use them silently. They are not the "
    "person's words: never answer, quote or mention them."
)
# What separates the words of a folded text.
NOT_WORD = re.compile(r"[^0-9a-z]+")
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

# What a date bounds: the end of something, its start, both, or what the words do not say.
ROLE_END = "end"
ROLE_START = "start"
ROLE_RANGE = "range"
ROLE_UNKNOWN = "unknown"
# The words before a date that make it an end, and those that make it a start, folded. Tới (until) is tối (evening)
# without its marks, so it counts only before a number; trước (before) after tuần or tháng is the last week or month,
# and từ (from) after thứ is Wednesday.
END_WORDS = (
    r"no later than|not later than|at the latest by|until|till|til|by|before|due|deadline|cho den|han chot|han|den|"
    r"(?<!tuan )(?<!thang )truoc|toi(?= ?\d)"
)
START_WORDS = (
    r"starting at|starting from|starting|start at|from|since|at|bat dau tu|bat dau luc|bat dau|vao luc|luc|(?<!thu )tu"
)
# An end before a day, which ends when that day starts.
BEFORE = re.compile(r"^(?:before|truoc)\b")
END_FIRST = re.compile(rf"^(?:{END_WORDS})\b ?")
START_FIRST = re.compile(rf"^(?:{START_WORDS})\b ?")
END_LAST = re.compile(rf"(?:^|\s)(?:{END_WORDS})$")
START_LAST = re.compile(rf"(?:^|\s)(?:{START_WORDS})$")
# A start and an end in one text, such as from 2pm to 4pm or từ 14h đến 16h.
RANGE = re.compile(r"^(?:(?:from|between|starting|tu) )?(?P<first>.+?) (?:to|until|till|and|den|toi|-|–) (?P<last>.+)$")
# How many days on the next working day is looked for.
WORKING_DAY_SEARCH = 31
# What the Act model is told to do with a date of each role.
ROLE_NOTES = {
    ROLE_END: "an end or a deadline: pass it to an end, until or deadline argument, never to a start",
    ROLE_START: "a start: pass it to a start argument",
    ROLE_RANGE: "a start and an end",
    ROLE_UNKNOWN: "the words do not say whether it starts or ends something",
}


@dataclass
class Resolution:
    """The records a message names: those found clearly, those with several close matches, those with none, and the
    references it carried, such as the open record and the records tagged. The names and codes MediLab asked about
    before in the conversation, those with no record that the conversation or its records already name, and the
    numbers and codes no record the person may read has, are left to the model."""

    found: list = field(default_factory=list)
    ambiguous: list = field(default_factory=list)
    missing: list = field(default_factory=list)
    references: list = field(default_factory=list)
    asked: list = field(default_factory=list)
    mentioned: list = field(default_factory=list)
    unseen: list = field(default_factory=list)
    latest: list = field(default_factory=list)

    def unclear(self):
        """The name or code the question asks about: the whole phrase of a record it names among several."""
        first = (self.ambiguous or self.missing or [{}])[0]
        return first.get("of") or first.get("text", "")


def dates(env, texts, now=None, message=""):
    """Each date text read in the person's time zone: its `role`, `start` and `end` as ISO moments with their offset,
    and `understood` as the model is told it; start, end and understood None for a text it cannot read, never a guess.

    The role says what the date bounds, from the words before it in the text, or else in the message: `end` after
    until, by, before, đến, tới, trước, cho đến or hạn, whose moment is the end and never the start; `start` after
    from, at, starting, lúc, từ or bắt đầu; `range` for a start and an end, such as from 2pm to 4pm; `unknown` when the
    words do not say. A day without a time runs to the end of the company's day, or ends when it starts after before
    or trước; a week runs from Monday to Sunday. An end given by a relative day, such as tomorrow or Friday, that falls
    on a day the company's working calendar does not work, also has `readings`: that day and the next working day, so
    the person is asked which they mean.

    >>> now = datetime(2026, 12, 8, 9, 0, tzinfo=ZoneInfo("Asia/Ho_Chi_Minh"))
    >>> dates(env, ["ngày mai 10h", "until 17:00", "from 2pm to 4pm"], now=now)
    [{"text": "ngày mai 10h", "role": "unknown", "start": "2026-12-09T10:00:00+07:00", "end": None,
      "understood": "Wednesday 9 December 2026, 10:00"},
     {"text": "until 17:00", "role": "end", "start": None, "end": "2026-12-08T17:00:00+07:00",
      "understood": "ends Tuesday 8 December 2026, 17:00"},
     {"text": "from 2pm to 4pm", "role": "range", "start": "2026-12-08T14:00:00+07:00",
      "end": "2026-12-08T16:00:00+07:00", "understood": "from Tuesday 8 December 2026, 14:00 to 16:00"}]
    >>> dates(env, ["by Saturday"], now=now)
    [{"text": "by Saturday", "role": "end", "start": None, "end": "2026-12-12T23:59:59+07:00",
      "understood": "ends Saturday 12 December 2026, at the end of the day",
      "readings": [{"end": "2026-12-12T23:59:59+07:00", "understood": "Saturday 12 December 2026"},
                   {"end": "2026-12-14T23:59:59+07:00", "understood": "Monday 14 December 2026"}]}]
    """
    zone = ZoneInfo(_person_zone(env))
    company = ZoneInfo(env.company.tz or "UTC")
    now = (now or datetime.now(zone)).astimezone(zone)
    working = _working_days(env)
    return [_read(text, now, zone, company, working, message) for text in texts]


def records(env, understanding, references, asked=(), known="", groups=(), message=""):
    """The records the understanding's names and codes stand for: a name or code of a referenced record is that
    record; else one the conversation knows, in `groups` from known.groups, that the text names or describes; else
    one looked up as the person through the assistant's record lookup. A phrase that names several records, such as
    "Cadmium and Lead tests of PTN.26.12.0126", is resolved one record at a time when it names none as a whole. A
    phrase that names a test's parameter, such as "my Lead test", is that test when the message names its sample by
    its whole lab code. A name read as a person's that names no person clearly but names a record other than a
    person that the conversation knows, such as Lead for a Lead test it listed, is that record. A text in `asked`, which MediLab asked about before, is not asked about again, and one with no record that `known`,
    the assistant's replies and the answers of their calls, or a referenced record names is not asked about. When
    the message points at records named before, such as with these or them, the records of the conversation's
    latest answer or change are noted.

    >>> records(env, understanding_with_names(["Pham Xuan Truong"]), [])
    Resolution(found=[{"model": "medilab.person", "id": 7, "name": "Phạm Xuân Trường", ...}], ambiguous=[],
               missing=[], references=[])
    """
    resolution = Resolution(references=list(references or ()))
    referenced = _referenced(env, resolution.references)
    remembered = [record for group in groups for record in group["records"]]
    coded = _coded(env)
    named_texts = [(name["text"], _kinds(name["kind"])) for name in understanding.names]
    named_texts += [(code, coded) for code in understanding.codes]
    sampled = _sampled(env, [message, *(text for text, _kinds in named_texts)])
    asked_before = {lookup.fold(text) for text in asked}
    known = _words(" ".join((known, *(_carried(record) for record in referenced))))
    carried = {}
    seen = set()
    for text, kinds in named_texts:
        if lookup.fold(text) in seen:
            continue
        seen.add(lookup.fold(text))
        found, offered = _remembered(text, kinds, referenced, remembered, carried, coded=kinds is coded)
        tested = None if kinds is coded else _tested(text, sampled)
        if tested and not (kinds == PERSON_KINDS and found):
            found, offered = [tested], []
        if not (found or offered) and lookup.fold(text) in asked_before:
            resolution.asked.append(text)
            continue
        if not (found or offered):
            found, offered = _found(env, text, kinds)
        if kinds == PERSON_KINDS and not found:
            found, offered = _known(text, remembered) or (found, offered)
        parts = [text] if found or kinds is coded else known_records.pieces(text)
        if len(parts) > 1:
            split = [(part, *_piece(env, part, kinds, referenced, remembered, carried, sampled)) for part in parts]
            if any(each or choices for _part, each, choices in split):
                for part, each, choices in split:
                    if each:
                        resolution.found += [{**chip(record), "text": part} for record in each]
                    elif choices:
                        resolution.ambiguous.append(
                            {"text": part, "of": text, "choices": [chip(record) for record in choices]}
                        )
                    else:
                        resolution.missing.append({"text": part, "kind": kinds[0]})
                continue
        if found:
            resolution.found += [{**chip(record), "text": text} for record in found]
        elif offered:
            resolution.ambiguous.append({"text": text, "choices": [chip(record) for record in offered]})
        elif _words(text) in known:
            resolution.mentioned.append(text)
        elif any(char.isdigit() for char in text):
            # A number or code the person wrote as it is is not asked about again: no record they may read has it.
            resolution.unseen.append(text)
        else:
            resolution.missing.append({"text": text, "kind": kinds[0]})
    if known_records.points(message):
        resolution.latest = [chip(record) for record in known_records.latest(groups)]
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
        together = [found for found in resolution.ambiguous if unclear.get("of") and found.get("of") == unclear["of"]]
        if len(together) > 1:
            return _several(env, unclear["of"], together)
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


def _several(env, text, unclear):
    """The question of which records a phrase that names several means, as one choice of several records: the
    closest of each record's phrase ticked, the others offered beside it."""
    # Imported here: the turn, whose package holds the events, imports this part.
    from odoo.addons.sol_assistant.services.turn import events  # ruff: ignore[import-outside-top-level]

    each = max(2, QUESTION_OPTIONS // len(unclear))
    offered, ticked, seen = [], [], set()
    for found in unclear:
        if found["choices"][0] not in ticked:
            ticked.append(found["choices"][0])
        for choice in found["choices"][:each]:
            if (choice["model"], choice["id"]) not in seen:
                seen.add((choice["model"], choice["id"]))
                offered.append(choice)
    records = [env[choice["model"]].browse(choice["id"]) for choice in offered]
    chosen = [env[choice["model"]].browse(choice["id"]) for choice in ticked]
    asked = asking(
        QUESTION_RECORDS,
        env._("Which records do you mean by %(text)s? I ticked the closest ones.", text=text),
        records=records,
        multiple=True,
        chosen=chosen,
    )
    return events.question(QUESTION_ID, asked, offered)


def facts_for_model(resolution, dates, figures=()):
    """What the Act model is told before it acts, as working notes it uses silently and never answers, quotes or
    mentions: the records found, by type, code and name, with their ids marked as read; the names still unclear; the
    amounts and quantities as read; and the dates as understood. Empty when there is nothing to note; never a message to the person.

    >>> facts_for_model(Resolution(found=[task_chip]), [{"text": "tomorrow 10:00", "start": "...", ...}])
    '<working_notes source="resolve">\\nWorking notes for you, ...\\n- Task TSK.0042 "Clean the bench", id 41 (read)...'
    """
    lines = []
    if resolution.found:
        lines.append("Records the person named, already read; use their ids without finding them again:")
        lines += [
            f'- {_written(found)}{" ".join(filter(None, (found["type"], found["code"])))} "{found["name"]}", '
            f"id {found['id']} (read)"
            for found in resolution.found
        ]
    if resolution.latest:
        lines.append(
            "Records of the latest answer or change in this conversation, which words such as these, them or his in "
            "the message point at:"
        )
        lines += [
            f'- {" ".join(filter(None, (found["type"], found["code"])))} "{found["name"]}", id {found["id"]}'
            for found in resolution.latest
        ]
    for unclear in resolution.ambiguous:
        lines.append(f'"{unclear["text"]}" matches several records; MediLab asks the person which one.')
    for unknown in resolution.missing:
        lines.append(f'"{unknown["text"]}" matches no record the person may read.')
    for text in resolution.asked:
        lines.append(
            f'MediLab asked the person earlier in this conversation which record "{text}" is: take it from their '
            "answer there, or ask them in your own words when they said none of the records offered; never look it "
            "up again."
        )
    for text in resolution.unseen:
        lines.append(
            f'"{text}" is no record the person may read. Tell them plainly, without asking, that no record they can '
            "see has it; a record held by another person, such as a task someone else holds, is not shown to them."
        )
    for text in resolution.mentioned:
        lines.append(
            f'"{text}" is named in this conversation or on the records it shows, but is no record the person may look '
            "up: use it as it is written."
        )
    lines += amounts.notes(figures)
    if dates:
        lines.append("Dates as understood, in the person's time zone:")
        for found in dates:
            if found["understood"] is None:
                lines.append(f'- "{found["text"]}": not understood; ask the person.')
                continue
            moments = "; ".join(f"{bound} {found[bound]}" for bound in ("start", "end") if found[bound])
            role = ROLE_NOTES[found.get("role", ROLE_UNKNOWN)]
            lines.append(f'- "{found["text"]}": {found["understood"]} ({moments}); {role}.')
            if found.get("readings"):
                day, working = found["readings"]
                lines.append(
                    f"  It falls on a day the laboratory does not work: ask the person whether they mean "
                    f"{day['understood']} ({day['end']}) or the next working day, {working['understood']} "
                    f"({working['end']})."
                )
    if not lines:
        return ""
    return "\n".join((NOTES_START, NOTES_SAY, *lines, NOTES_END))


def _person_zone(env):
    return env.context.get("tz") or env.user.tz or env.company.tz or "UTC"


def _working_days(env):
    """Whether the company's working calendar works on a day, read as MediLab reads it for due dates; every day when
    the person may not read the calendar."""
    tests = env[MODEL_SAMPLE_TEST]

    def working(day):
        try:
            return tests._is_working_day(tests._end_of_day(day))
        except AccessError:
            return True

    return working


def _read(text, now, zone, company, working, message=""):
    """One date text as its role, start, end and what was understood; start, end and understood None when it cannot
    be read."""
    folded = lookup.fold(text)
    afternoon = bool(AFTERNOON.search(folded))
    ranged = RANGE.match(folded)
    if ranged:
        found = _range(text, ranged, now, zone, company, afternoon)
        if found:
            return found
    role, rest, before = _role(folded, lookup.fold(message))
    unread = {"text": text, "role": role, "start": None, "end": None, "understood": None}
    try:
        read = _parsed(rest, now.date(), afternoon)
    except ValueError:
        return unread
    if read is None:
        return unread
    day, span, moment, relative = read
    if span:
        first, last = span
        start = datetime.combine(first, time(), zone)
        end = datetime.combine(last, END_OF_DAY, company).astimezone(zone)
        if role == ROLE_END:
            return {**unread, "end": end.isoformat(), "understood": f"ends {_day_name(last)}"}
        if role == ROLE_START:
            return {**unread, "start": start.isoformat(), "understood": f"starts {_day_name(first)}"}
        return {
            **unread,
            "start": start.isoformat(),
            "end": end.isoformat(),
            "understood": f"{_day_name(first)} to {_day_name(last)}",
        }
    day = day or now.date()
    if role == ROLE_END:
        return _end(unread, before, day, moment, relative, zone, company, working)
    if moment is None:
        start = datetime.combine(day, time(), zone)
        if role == ROLE_START:
            return {**unread, "start": start.isoformat(), "understood": f"starts {_day_name(day)}"}
        end = datetime.combine(day, END_OF_DAY, company).astimezone(zone)
        return {
            **unread,
            "start": start.isoformat(),
            "end": end.isoformat(),
            "understood": f"{_day_name(day)}, the whole day",
        }
    start = datetime.combine(day, moment, zone)
    said = f"{_day_name(day)}, {moment:%H:%M}"
    return {**unread, "start": start.isoformat(), "understood": f"starts {said}" if role == ROLE_START else said}


def _end(unread, before, day, moment, relative, zone, company, working):
    """A date that ends something: its moment as the end, never the start, and both readings when a relative day
    falls on a day the laboratory does not work."""
    if moment is None and before:
        end = datetime.combine(day, time(), zone)
        return {**unread, "end": end.isoformat(), "understood": f"ends before {_day_name(day)} starts"}

    def ending(on):
        if moment is None:
            return datetime.combine(on, END_OF_DAY, company).astimezone(zone)
        return datetime.combine(on, moment, zone)

    said = "at the end of the day" if moment is None else f"{moment:%H:%M}"
    found = {**unread, "end": ending(day).isoformat(), "understood": f"ends {_day_name(day)}, {said}"}
    if relative and not working(day):
        following = next(
            (
                day + timedelta(days=offset)
                for offset in range(1, WORKING_DAY_SEARCH)
                if working(day + timedelta(offset))
            ),
            None,
        )
        if following:
            found["readings"] = [
                {"end": ending(on).isoformat(), "understood": _day_name(on)} for on in (day, following)
            ]
    return found


def _range(text, ranged, now, zone, company, afternoon):
    """A text that gives a start and an end, such as from 2pm to 4pm; None when either side cannot be read, or the end
    is not after the start. The end's day is the start's when it names none."""
    try:
        first = _parsed(ranged["first"], now.date(), afternoon)
        last = _parsed(ranged["last"], now.date(), afternoon)
    except ValueError:
        return None
    if first is None or last is None:
        return None
    first_day = first[0] or (first[1] and first[1][0]) or now.date()
    last_day = last[0] or (last[1] and last[1][1]) or first_day
    start = datetime.combine(first_day, first[2] or time(), zone)
    if last[2] is None:
        end = datetime.combine(last_day, END_OF_DAY, company).astimezone(zone)
    else:
        end = datetime.combine(last_day, last[2], zone)
    if end <= start:
        return None
    begins = _day_name(first_day) + (f", {first[2]:%H:%M}" if first[2] else "")
    ends = (
        f"{last[2]:%H:%M}"
        if last[2] and last_day == first_day
        else _day_name(last_day) + (f", {last[2]:%H:%M}" if last[2] else "")
    )
    return {
        "text": text,
        "role": ROLE_RANGE,
        "start": start.isoformat(),
        "end": end.isoformat(),
        "understood": f"from {begins} to {ends}",
    }


def _role(folded, message):
    """What the date bounds, from the words it starts with, or else the words right before it in the message; the text
    without the words that said it; and whether the end is before the date."""
    for role, first in ((ROLE_END, END_FIRST), (ROLE_START, START_FIRST)):
        said = first.match(folded)
        if said:
            return role, folded[said.end() :], role == ROLE_END and bool(BEFORE.match(said.group()))
    where = message.find(folded) if folded else -1
    if where > 0:
        before = message[:where].rstrip()
        for role, last in ((ROLE_END, END_LAST), (ROLE_START, START_LAST)):
            said = last.search(before)
            if said:
                return role, folded, role == ROLE_END and bool(BEFORE.match(said.group().strip()))
    return ROLE_UNKNOWN, folded, False


def _parsed(folded, today, afternoon):
    """The day, span, time of day and whether the day is relative, that a folded text names; None when it names none or
    leaves a number unread, and ValueError for a date or time that does not exist."""
    day, span, rest, relative = _day(folded, today)
    moment, rest = _time(rest, afternoon)
    if re.search(r"\d", rest) or (day is None and span is None and moment is None):
        return None
    return day, span, moment, relative


def _day(folded, today):
    """The day or the span of days a folded text names, the text without it, and whether the day is relative to today,
    such as tomorrow or Friday; ValueError for a date that does not exist."""
    for pattern, order in ((ISO_DATE, "ymd"), (VIETNAMESE_DATE, "dmy"), (DAY_MONTH, "dmy")):
        found = pattern.search(folded)
        if found:
            parts = dict(zip(order, found.groups(), strict=True))
            year = int(parts["y"]) if parts["y"] else today.year
            year += 2000 if year < 100 else 0
            return date(year, int(parts["m"]), int(parts["d"])), None, _cut(folded, found), False
    for pattern, day_group, month_group in ((DAY_OF_MONTH, 1, 2), (MONTH_OF_DAY, 2, 1)):
        found = pattern.search(folded)
        if found:
            day = date(today.year, MONTHS[found.group(month_group)], int(found.group(day_group)))
            return day, None, _cut(folded, found), False
    found = IN_DAYS.search(folded)
    if found:
        return today + timedelta(days=int(found.group(1) or found.group(2))), None, _cut(folded, found), True
    which = _which(folded)
    weekday, rest = _word(folded, WEEKDAY_WORDS)
    if weekday is not None:
        monday = today - timedelta(days=today.weekday())
        if which == "next":
            return monday + timedelta(weeks=1, days=weekday), None, _strip(rest), True
        if which == "last":
            return monday - timedelta(weeks=1) + timedelta(days=weekday), None, _strip(rest), True
        if which == "this":
            return monday + timedelta(days=weekday), None, _strip(rest), True
        return today + timedelta(days=(weekday - today.weekday()) % 7), None, rest, True
    offset, rest = _word(folded, DAY_WORDS)
    if offset is not None:
        return today + timedelta(days=offset), None, rest, True
    if which and _has(folded, WEEK_WORDS):
        monday = today - timedelta(days=today.weekday()) + timedelta(weeks={"next": 1, "last": -1}.get(which, 0))
        return None, (monday, monday + timedelta(days=6)), _strip(folded), True
    if which and _has(folded, MONTH_WORDS):
        first = _month(today.replace(day=1), {"next": 1, "last": -1}.get(which, 0))
        return None, (first, _month(first, 1) - timedelta(days=1)), _strip(folded), True
    return None, None, folded, False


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


def _remembered(text, kinds, referenced, remembered, carried, coded=False):
    """The records the text names among the message's references, the first, or else among the records the
    conversation knows: those it names by their code or every word of their name, or else, for a name, those it
    describes with the names they carry. Records of several kinds are each found; several of one kind are offered."""
    named = _named(text, referenced)
    if named:
        return named[:1], []
    allowed = [record for record in remembered if _allowed(record, kinds)]
    matched = _named(text, allowed)
    if not matched and not coded:
        matched = [
            record
            for record in allowed
            if known_records.describes(text, record, _carried_of(record, carried) if kinds == RECORD_KINDS else "")
        ]
    return _by_model(matched)


def _known(text, remembered):
    """The records other than people the conversation knows that a name read as a person's names by their code or
    the words of their name, such as Lead for the Lead test, as _by_model gives them; None when it names none."""
    records = [record for record in remembered if record._name not in LOOKUP_KINDS["person"]]
    matched = _named(text, records) or [record for record in records if known_records.describes(text, record)]
    return _by_model(matched) if matched else None


def _by_model(matched):
    """The records found, one of each kind, or those offered when several are of one kind."""
    by_model = {}
    for record in matched:
        by_model.setdefault(record._name, []).append(record)
    several = next((found for found in by_model.values() if len(found) > 1), None)
    if several:
        return [], several[:SUGGESTIONS]
    return [found[0] for found in by_model.values()], []


def _found(env, text, kinds):
    """The record the lookup finds for the text, or the records it offers to choose from. A text that is a record's
    own code or name names it rather than a record found through it, such as an order rather than its test request,
    and its own code rather than a name that carries it, such as a sample rather than a task named after it."""
    clear, choices = _looked_up(env, text, kinds)
    clear = _named(text, clear) or clear
    if len(clear) == 1:
        return clear, []
    return [], clear or choices


def _piece(env, text, kinds, referenced, remembered, carried, sampled):
    """The records one record's phrase of a phrase that names several stands for, as records reads a phrase, looked up
    without the words that name no record of their own."""
    found, offered = _remembered(text, kinds, referenced, remembered, carried)
    tested = _tested(text, sampled)
    if tested and not (kinds == PERSON_KINDS and found):
        return [tested], []
    if found or offered:
        return found, offered
    found, offered = _found(env, known_records.content(text), kinds)
    if kinds == PERSON_KINDS and not found:
        return _known(text, remembered) or (found, offered)
    return found, offered


def _sampled(env, texts):
    """The tests the person reads of each sample the texts name by its whole lab code, by the code's key."""
    # Imported here: the operations import the services this part is one of.
    from odoo.addons.sol_assistant.operations.sample_tests import samples_by_code  # ruff: ignore[import-outside-top-level]

    words = {
        word
        for text in texts
        for word in lookup.words_of(text or "")
        if any(char.isdigit() for char in word) and any(char.isalpha() for char in word)
    }
    sampled = {}
    for word in words:
        key = lookup.code_key(word)
        if key in sampled:
            continue
        for sample, tests in samples_by_code(env, word).items():
            if lookup.code_key(sample.code) == key:
                sampled[key] = tests
    return sampled


def _tested(text, sampled):
    """The test the phrase names by its parameter, such as Lead in "my Lead test of PTN.26.12.0126", among the tests of
    the sample it names by its lab code, or else of the samples the message names; None when it names none of them, or
    several, clearly."""
    # Imported here: the operations import the services this part is one of.
    from odoo.addons.sol_assistant.operations.sample_tests import parameter_matches  # ruff: ignore[import-outside-top-level]

    if not sampled:
        return None
    words = known_records.content(text).split()
    own = [lookup.code_key(word) for word in words if lookup.code_key(word) in sampled]
    named = " ".join(word for word in words if lookup.code_key(word) not in sampled)
    if not named.strip(lookup.WORD_MARKS):
        return None
    meant = [found for key in own or sampled if (found := parameter_matches(sampled[key], named)[0])]
    return meant[0] if len(meant) == 1 else None


def _named(text, records):
    """The records the text names: those whose own code it is, else those it names by their code or every word of
    their name."""
    owned = [record for record in records if _owns(text, record)]
    return owned or [record for record in records if _names(text, record)]


def _owns(text, record):
    """Whether the text is the record's own code."""
    code = lookup.described(record)["code"]
    return bool(code) and lookup.code_key(text) == lookup.code_key(code)


def _allowed(record, kinds):
    """Whether a name of the kinds may stand for the record: a person's name for a person, a record's for any other."""
    person = record._name in LOOKUP_KINDS["person"]
    if kinds == PERSON_KINDS:
        return person
    return True if "person" in kinds else not person


def _carried_of(record, carried):
    """The names the record carries, read once for a message."""
    key = (record._name, record.id)
    if key not in carried:
        carried[key] = _carried(record)
    return carried[key]


def _referenced(env, references):
    """The records of the message's references that the person may read."""
    found = []
    for reference in references:
        if reference.get("model") in env and isinstance(reference.get("id"), int):
            record = env[reference["model"]].search([("id", "=", reference["id"])], limit=1)
            found += list(record)
    return found


def _written(found):
    """The text the person wrote for a record found through another of its names, such as an order's number for its
    test request, as the start of its note line."""
    text = found.get("text", "")
    if not text or lookup.code_key(text) == lookup.code_key(found["code"] or ""):
        return ""
    return f'"{text}": '


def _words(text):
    """A text folded to its words, each between spaces, so a name is found only as whole words of another text."""
    return f" {' '.join(NOT_WORD.sub(' ', lookup.fold(text)).split())} "


def _carried(record):
    """The names and codes a record carries in its stored text and link fields, such as the contact of a handover
    record, as far as the person may read them."""
    values = []
    for name, field_ in record._fields.items():
        if field_.type not in ("char", "many2one") or not field_.store or field_.groups:
            continue
        try:
            value = record[name]
            values.append(value.display_name if field_.type == "many2one" else value)
        except AccessError:
            continue
    return " ".join(value for value in values if isinstance(value, str) and value)


def _names(text, record):
    """Whether the text names the record by its code or by every word of its name."""
    code = lookup.described(record)["code"]
    if code and lookup.code_key(text) == lookup.code_key(code):
        return True
    name = lookup.fold(record.display_name)
    return any(lookup.name_score(reading, name) >= WORDS_SCORE for reading in lookup.readings(text))
