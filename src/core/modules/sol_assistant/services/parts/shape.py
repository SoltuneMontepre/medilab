"""The shape of a reply, held to what makes it read at a glance: lists for what is listed, short prose and lists, no
heading, nothing said about the exchange itself, nothing announced and left undone, the person's language without
glosses, no inline code, no dash joining two clauses, a guide when the assistant cannot do something and a next step
when the person does not know how. The checks read the text and the turn's facts only; no model is called. English and
Vietnamese, with or without accents, are compared folded."""

import re
from dataclasses import dataclass

from odoo.addons.sol_assistant.constants.guide import HELP_WORDS, LIST_ITEMS
from odoo.addons.sol_assistant.services.language import (
    COMMON,
    ENGLISH,
    LANGUAGE_NAMES,
    MARKED,
    VIETNAMESE,
    language_of,
)
from odoo.addons.sol_assistant.services.lookup import fold

RULE_LIST = "should_be_list"
RULE_LONG = "too_long"
RULE_HEADING = "heading"
RULE_UNFINISHED = "unfinished"
RULE_LANGUAGE = "other_language"
RULE_GLOSS = "gloss"
RULE_CODE = "inline_code"
RULE_CANNOT = "cannot_without_guide"
RULE_NEXT_STEP = "no_next_step"
RULE_DASH = "em_dash"
RULE_META = "meta"
RULE_TABLE = "table"
RULES = (
    RULE_LANGUAGE,
    RULE_TABLE,
    RULE_HEADING,
    RULE_META,
    RULE_LIST,
    RULE_LONG,
    RULE_GLOSS,
    RULE_CODE,
    RULE_DASH,
    RULE_UNFINISHED,
    RULE_CANNOT,
    RULE_NEXT_STEP,
)

# The most words of one list item, and the things one paragraph lists from which it is a list.
ITEM_WORDS = 12
SERIES = 3
# Vietnamese words are counted by syllable: a word has about this many.
SYLLABLES_PER_WORD = 1.5
# The share of words that are Vietnamese syllables from which a text without marks is Vietnamese.
PLAIN_VIETNAMESE_SHARE = 0.8
# The longest sentence a note to the model quotes.
QUOTED = 160
# What separates the facts of one record on its line of a list.
FACTS_SEPARATOR = " · "
# What says how many records a list leaves out, in the reply's language.
MORE = {VIETNAMESE: "Và {count} mục khác.", ENGLISH: "And {count} more."}

# What the model is told of each rule its reply broke.
RULE_NOTES = {
    RULE_TABLE: f"It has a table: write the records as a list, one record a line, its code first and then its "
    f"facts on the same line separated by {FACTS_SEPARATOR.strip()!r}, at most {LIST_ITEMS} lines, and offer the rest "
    "with question_ask.",
    RULE_LIST: "A paragraph lists three or more things of one kind: write them as a list, one short item a line.",
    RULE_LONG: f"It is too long: at most {HELP_WORDS} words of prose unless the person asked for detail, at most "
    f"{LIST_ITEMS} list items or steps of at most {ITEM_WORDS} words each. Offer the rest instead of writing it.",
    RULE_HEADING: "It has a heading, or a bold line standing in for one: start with the answer.",
    RULE_UNFINISHED: "It ends by saying what you will do: do it now, or end with what you found.",
    RULE_LANGUAGE: "It is not written in {language}, the language of the person's message: write all of it in "
    "{language}.",
    RULE_GLOSS: "It adds a translation in brackets after a term: write each term once, in the reply's language.",
    RULE_CODE: "It wraps a code or a term in backticks: write it as plain text.",
    RULE_CANNOT: "It says you cannot do something without showing where the person does it: call guide_where.",
    RULE_NEXT_STEP: "The person does not know how, and it ends without a next step: end with the first thing they do, "
    "ask with question_ask, or show where with guide_where.",
    RULE_DASH: "It joins two clauses with a dash: write them as two sentences.",
    RULE_META: 'It answers a note or talks about the exchange itself, such as "You\'re right" or "Here is the '
    'corrected version": say only what answers the person.',
}
NOTE = (
    "This note is from MediLab's check of your last reply, not from the person. Do not answer it, thank for it or "
    "mention it, and do not mention your last reply. Write the reply again as an answer to the person's message only, "
    "without these faults:\n{rules}"
)

WORD = re.compile(r"[^\W\d_]+")
# A row of a Markdown table, and the row under its header that marks its columns, such as | --- | :--: |.
TABLE_ROW = re.compile(r"^\s*\|.*\|\s*$")
TABLE_RULE = re.compile(r"^\s*\|?\s*:?-{3,}:?\s*(?:\|\s*:?-{3,}:?\s*)*\|?\s*$")
# A cell that says nothing, such as a dash for no value.
EMPTY_CELL = re.compile(r"^[\s\-—–]*$")
LIST_MARK = re.compile(r"^\s*(?:[-*+•]|\d+[.)])\s+")
SENTENCE_END = re.compile(r"(?<=[.!?…])\s+")
HEADING = re.compile(r"^\s*#{1,6}\s+\S")
# A line all in bold, of a few words and no sentence's end, which stands in for a heading.
BOLD_LINE = re.compile(r"^\s*(\*\*|__)(?P<words>[^*_\n.!?]{1,60}?)\1\s*:?\s*$")
# A colon that opens a series, and what separates its things: commas, semicolons and the last joining word.
COLON = re.compile(r":\s+(?=\S)")
SEPARATORS = re.compile(
    r"\s*[,;]\s*(?:and then |and |or |then |va |hoac |roi |sau do )?|\s+(?:and then|and|or|then|va|hoac|roi|sau do)\s+"
)
# Words that mark the steps of a sequence, compared folded.
SEQUENCE = re.compile(
    r"\b(?:first(?:ly)?|second(?:ly)?|third(?:ly)?|then|next|after that|afterwards|finally|lastly"
    r"|dau tien|truoc tien|thu nhat|thu hai|thu ba|sau do|tiep theo|tiep den|cuoi cung)\b"
)
# A sentence that says what the assistant will do, compared folded.
ANNOUNCE = re.compile(
    r"^\W*(?:(?:now|next|first|so|ok|okay|bay gio|tiep theo|truoc tien|vay)\W+)?"
    r"(?:let me|let's|i'll|i will|i'm going to|i am going to|i need to|i have to|i must|i should"
    r"|i'm (?:now )?(?:looking|checking|searching|finding|going)|i am (?:now )?(?:looking|checking|searching|finding)"
    r"|(?:de )?(?:toi|minh|em) (?:se|can|phai|dang|xin|di)|de (?:toi|minh|em))\b"
)
# The assistant saying it cannot do something, compared folded.
CANNOT = re.compile(
    r"\b(?:i|we) (?:cannot|can not|can't|am not able|am unable|am not allowed|are not able|are unable"
    r"|(?:do not|don't) have (?:access|permission|the right)|have no (?:access|permission))"
    r"|\b(?:i'm|we're) (?:not able|unable|not allowed)|\bnot something i can\b"
    r"|\b(?:toi|minh|em|tro ly) (?:khong|chua) (?:the|duoc phep|co quyen|ho tro)\b"
    r"|\b(?:toi|minh|em) khong lam (?:duoc|viec nay duoc)\b"
)
# A sentence that answers a note or talks about the exchange itself, compared folded; an apology for what the
# assistant cannot do is not one.
META = re.compile(
    r"^\W*(?:you're|you are|you were) (?:right|correct|absolutely right)\b|\bgood catch\b"
    r"|\bthanks? (?:you )?for (?:the |your )?(?:note|correction|feedback|pointing|catching)"
    r"|\bhere(?: is|'s) (?:the |my |a |an )?(?:corrected|revised|updated|fixed|rewritten|shorter|new) "
    r"(?:version|answer|reply|response|text)"
    r"|\b(?:the |my )?(?:corrected|revised|rewritten) (?:version|answer|reply|response)\b"
    r"|\bas (?:noted|mentioned|said|stated|explained) (?:above|before|earlier|previously)\b"
    r"|^\W*as (?:you )?requested\b"
    r"|\b(?:apologi[sz]e|sorry|apologies) for (?:the |my |any |that )?"
    r"(?:confusion|mistake|error|oversight|misunderstanding|previous)"
    r"|\blet me (?:correct|rephrase|rewrite|revise|fix) (?:that|this|myself|my|the)\b"
    r"|\b(?:based on|per|following) (?:the|your) (?:note|feedback|correction|instructions?)\b"
    r"|\bi (?:misunderstood|made a mistake|was wrong)\b"
    r"|\b(?:my|the) (?:previous|last|earlier) (?:reply|answer|response|message)\b"
    r"|^\W*i see (?:that )?(?:the |this |it ).*\bnot\b"
    r"|^\W*(?:ban|anh|chi) (?:noi )?dung(?: roi| a| day)?\W*$|^\W*(?:ban|anh|chi) noi dung\b"
    r"|\bday la (?:ban|cau tra loi) (?:da |duoc )?(?:sua|chinh sua|cap nhat|viet lai)"
    r"|\bnhu (?:da|toi da) (?:luu y|neu|de cap|noi|giai thich)\b"
    r"|^\W*theo yeu cau(?: cua ban)?(?:\W*$|,)"
    r"|\bxin loi vi (?:su |da )?(?:nham lan|sai sot|nham|hieu nham)"
    r"|\bcam on (?:ban )?(?:da |vi da )?(?:chi ra|nhac|gop y|sua)"
    r"|\bde (?:toi|minh|em) (?:sua|chinh|viet) lai\b"
    r"|\b(?:toi|minh|em) (?:da )?hieu nham\b"
    r"|\b(?:cau tra loi|ban tra loi) (?:truoc|vua roi|truoc do)\b"
    r"|\bdua (?:tren|theo) ghi chu\b"
    r"|^\W*(?:toi|minh|em) thay (?:rang )?.*\bkhong phai\b"
)
BACKTICKS = re.compile(r"`+")
INLINE_CODE = re.compile(r"`[^`\n]+`|```")
FENCE = re.compile(r"^\s*```")
# A dash between two words, which joins two clauses; ranges between numbers are left alone.
DASH = re.compile(r"(?<=[^\s\d])\s*[—–]\s*(?=[^\W\d])|(?<=[^\s\d])\s+-\s+(?=[^\W\d])")
BRACKETS = re.compile(r"[(\[]([^()\[\]\n]{2,80})[)\]]")
# A Vietnamese syllable written without its marks: an English word rarely is one.
SYLLABLE = re.compile(r"^(?:ngh|ng|nh|ch|gh|gi|kh|ph|qu|th|tr|[bcdghklmnpqrstvx])?[aeiouy]{1,3}(?:ch|ng|nh|[cmnpt])?$")


@dataclass
class Facts:
    """What the wiring knows of the turn, which the reply's shape is held to."""

    # The language of the person's message, and of their interface when the message is too short to tell.
    language: str | None = None
    interface_language: str | None = None
    # Whether the person asked for detail, or how to do something.
    asked_detail: bool = False
    asked_steps: bool = False
    # Whether the reply answers from the guide.
    help_answer: bool = False
    # Whether the turn shows a guide block, a question block or a next step beside the text.
    has_guide_block: bool = False
    has_question_block: bool = False
    has_next_step: bool = False
    # Whether the text says the assistant cannot do something; check() sets it.
    said_cannot: bool = False
    administrator: bool = False


@dataclass(frozen=True)
class Failure:
    """A rule the reply breaks, the sentence that breaks it, empty for the reply as a whole, and a plain note."""

    rule: str
    sentence: str
    note: str = ""


@dataclass(frozen=True)
class Line:
    """A line of the reply: its list mark, empty for prose, and its text without the mark."""

    mark: str
    body: str

    @property
    def item(self):
        return bool(self.mark)


def folded(text):
    """A text folded for the patterns, with curly apostrophes written straight."""
    return fold(text.replace("’", "'"))


def lines_of(text):
    """The reply's lines, each with its list mark.

    Example: lines_of("Steps:\\n- Open it") is [Line("", "Steps:"), Line("- ", "Open it")]."""
    found = []
    for line in (text or "").split("\n"):
        mark = LIST_MARK.match(line)
        found.append(Line(mark.group(0) if mark else "", line[mark.end() :] if mark else line))
    return found


def split_sentences(body):
    """The sentences of one line.

    Example: split_sentences("It is done. Open it.") is ["It is done.", "Open it."]."""
    return [part.strip() for part in SENTENCE_END.split(body) if part.strip()]


def sentence_list(text):
    """Every sentence of the reply, list items included, in order.

    Example: sentence_list("A test. B test.\\n- C") is ["A test.", "B test.", "C"]."""
    return [sentence for line in lines_of(text) for sentence in split_sentences(line.body)]


def tables(lines):
    """The Markdown tables of the reply, each as the index of its first and last line: a header row, the row that
    marks its columns, and its rows."""
    found, index = [], 0
    while index < len(lines) - 1:
        first, second = lines[index], lines[index + 1]
        if not first.item and TABLE_ROW.match(first.body) and TABLE_RULE.match(second.body):
            last = index + 1
            while last + 1 < len(lines) and not lines[last + 1].item and TABLE_ROW.match(lines[last + 1].body):
                last += 1
            found.append((index, last))
            index = last + 1
        else:
            index += 1
    return found


def cells(row):
    """The cells of a table row that say something."""
    return [cell.strip() for cell in row.strip().strip("|").split("|") if not EMPTY_CELL.match(cell)]


def table_list(lines, start, end, language):
    """A table as a list, one record a line: its first cell, such as the record's code, then the others on the same
    line separated by FACTS_SEPARATOR, at most LIST_ITEMS lines, then how many it leaves out.

    Example: the table "| Sample | Value |\\n| --- | --- |\\n| PTN.26.12.0126 | 0.12 mg/kg |" is
    [Line("- ", "PTN.26.12.0126 · 0.12 mg/kg")]."""
    rows = [cells(line.body) for line in lines[start + 2 : end + 1]]
    rows = [row for row in rows if row]
    listed = [Line("- ", FACTS_SEPARATOR.join(row)) for row in rows[:LIST_ITEMS]]
    if len(rows) > LIST_ITEMS:
        listed.append(Line("", MORE.get(language, MORE[ENGLISH]).format(count=len(rows) - LIST_ITEMS)))
    return listed


def is_heading(line):
    """Whether a line of prose is a heading or a bold line standing in for one."""
    return not line.item and bool(HEADING.match(line.body) or BOLD_LINE.match(line.body))


def paragraphs(lines):
    """The runs of prose lines between blank lines, list items and headings, each as its sentences."""
    runs, current = [], []
    for line in lines:
        if line.item or not line.body.strip() or is_heading(line):
            if current:
                runs.append(current)
            current = []
            continue
        current.extend(split_sentences(line.body))
    if current:
        runs.append(current)
    return runs


def list_runs(lines):
    """The lists of the reply, each as its items; blank lines between items do not end a list."""
    runs, current = [], []
    for line in lines:
        if line.item:
            current.append(line.body)
        elif line.body.strip():
            if current:
                runs.append(current)
            current = []
    if current:
        runs.append(current)
    return runs


def word_count(text, language):
    """The words of a text, a Vietnamese one counted by syllables and turned into words."""
    count = len(WORD.findall(text))
    return count / SYLLABLES_PER_WORD if language == VIETNAMESE else count


def written_language(text):
    """The language of a text, as language_of tells it, with Vietnamese typed without marks told from English by its
    syllables.

    Example: written_language("Ban co hai viec den han hom nay") is "vi"."""
    language = language_of(text)
    words = [fold(word) for word in WORD.findall(text)]
    if language == ENGLISH and words:
        syllables = sum(1 for word in words if SYLLABLE.match(word))
        if syllables / len(words) >= PLAIN_VIETNAMESE_SHARE:
            return VIETNAMESE
    return language


def reply_language(text, facts):
    """The language the reply is written in, else the one it should be."""
    return written_language(BRACKETS.sub(" ", text)) or facts.language or facts.interface_language


def series(sentence):
    """The things a sentence lists after a colon, such as "this flow: they pay, you confirm, it posts"."""
    found = COLON.split(folded(sentence), maxsplit=1)
    if len(found) < 2:
        return []
    return [part for part in SEPARATORS.split(found[1].rstrip(".!?…")) if WORD.search(part)]


def enumerates(sentences):
    """Whether a paragraph lists three or more things of one kind: a series after a colon, or a sequence of steps."""
    if any(len(series(sentence)) >= SERIES for sentence in sentences):
        return True
    return len(SEQUENCE.findall(folded(" ".join(sentences)))) >= SERIES


def about_exchange(sentence):
    """Whether a sentence answers a note or talks about the exchange itself.

    Example: about_exchange("Here is the corrected version.") is True."""
    return bool(META.search(folded(sentence)))


def announces(sentence):
    """Whether a sentence says what the assistant will do."""
    return bool(ANNOUNCE.match(folded(sentence)))


def unfinished_tail(lines):
    """The sentences at the end of the reply that announce what the assistant will do, or a lead-in that opens
    nothing; empty when the reply ends with an answer or a list."""
    last = next((line for line in reversed(lines) if line.body.strip()), None)
    if last is None or last.item:
        return []
    parts = split_sentences(last.body)
    if parts and parts[-1].endswith(":"):
        return parts[-1:]
    tail = []
    for sentence in reversed(parts):
        if not announces(sentence):
            break
        tail.insert(0, sentence)
    return tail


def english_like(words):
    """Whether the words in brackets are English: without marks, mostly not Vietnamese syllables, not a name."""
    if any(MARKED.search(word.lower()) for word in words):
        return False
    if any(len(word) > 1 and (word.isupper() or not word[1:].islower()) for word in words):
        return False
    if len(words) == 1 and words[0][0].isupper():
        return False
    foreign = sum(1 for word in words if not SYLLABLE.match(fold(word)))
    return foreign / len(words) >= 0.5


def vietnamese_like(words):
    """Whether the words in brackets are Vietnamese, with or without marks, and not a person's name."""
    if all(word[0].isupper() for word in words):
        return False
    if any(MARKED.search(word.lower()) for word in words):
        return True
    plain = [fold(word) for word in words]
    return len(words) >= 2 and all(SYLLABLE.match(word) for word in plain) and any(word in COMMON for word in plain)


def glosses(sentence, language):
    """The brackets of a sentence that translate the term before them into the other language."""
    found = []
    for match in BRACKETS.finditer(sentence):
        inner = match.group(1)
        words = WORD.findall(inner)
        if not words or re.search(r"\d", inner):
            continue
        if (language == VIETNAMESE and english_like(words)) or (language != VIETNAMESE and vietnamese_like(words)):
            found.append(match.group(0))
    return found


def check(text, facts):
    """The rules the reply breaks, in the order of RULES; it sets facts.said_cannot.

    Example: check("I need to find it in your task list.", Facts(language="en")) is
    [Failure("unfinished", "I need to find it in your task list.", ...)]."""
    lines = lines_of(text)
    language = reply_language(text, facts)
    found = []

    def fail(rule, sentence="", note=""):
        failure = Failure(rule, sentence, note or RULE_NOTES[rule].format(language=LANGUAGE_NAMES.get(language, "")))
        if failure not in found:
            found.append(failure)

    expected = facts.language or facts.interface_language
    written = written_language(BACKTICKS.sub("", text))
    if expected and written and written != expected:
        fail(RULE_LANGUAGE, note=RULE_NOTES[RULE_LANGUAGE].format(language=LANGUAGE_NAMES.get(expected, expected)))
    for start, _end in tables(lines):
        fail(RULE_TABLE, lines[start].body.strip())
    for line in lines:
        if is_heading(line):
            fail(RULE_HEADING, line.body.strip())
    for sentences in paragraphs(lines):
        if enumerates(sentences):
            fail(RULE_LIST, " ".join(sentences))
    prose = " ".join(line.body for line in lines if not line.item and not is_heading(line))
    if not facts.asked_detail and word_count(prose, language) > HELP_WORDS:
        fail(RULE_LONG)
    for items in list_runs(lines):
        if len(items) > LIST_ITEMS:
            fail(RULE_LONG)
        for item in items:
            # A record's line is held to the length of each of its facts.
            if max(word_count(fact, language) for fact in item.split(FACTS_SEPARATOR)) > ITEM_WORDS:
                fail(RULE_LONG, item.strip())
    sentences = sentence_list(text)
    for sentence in sentences:
        if about_exchange(sentence):
            fail(RULE_META, sentence)
        if glosses(sentence, language):
            fail(RULE_GLOSS, sentence)
        if INLINE_CODE.search(sentence):
            fail(RULE_CODE, sentence)
        if DASH.search(sentence):
            fail(RULE_DASH, sentence)
    for sentence in unfinished_tail(lines):
        fail(RULE_UNFINISHED, sentence)
    facts.said_cannot = any(CANNOT.search(folded(sentence)) for sentence in sentences)
    if facts.said_cannot and not facts.has_guide_block:
        fail(RULE_CANNOT, next(sentence for sentence in sentences if CANNOT.search(folded(sentence))))
    if facts.asked_steps and not (facts.has_next_step or facts.has_question_block or facts.has_guide_block):
        fail(RULE_NEXT_STEP)
    return sorted(found, key=lambda failure: RULES.index(failure.rule))


def note_for_model(failures, facts):
    """The one message that sends the reply back to the model, in English, a line for each rule broken with the first
    sentence that broke it.

    Example: note_for_model([Failure("heading", "**Steps**", ...)], Facts()) is "This note is from MediLab's check of
    your last reply, not from the person. ... without these faults:\\n- It has a heading, ... For example:
    \\"**Steps**\\"." """
    notes = {}
    for failure in failures:
        if failure.rule in notes:
            continue
        note = failure.note or RULE_NOTES[failure.rule].format(
            language=LANGUAGE_NAMES.get(facts.language or facts.interface_language, "")
        )
        if failure.sentence:
            quoted = failure.sentence if len(failure.sentence) <= QUOTED else failure.sentence[:QUOTED] + "…"
            note += f' For example: "{quoted}".'
        notes[failure.rule] = note
    return NOTE.format(rules="\n".join(f"- {note}" for note in notes.values()))


def undashed(sentence):
    """A sentence with a dash joining two clauses written as two sentences; dashes around an aside become commas."""
    parts = DASH.split(sentence)
    if len(parts) == 2:
        first, second = parts[0].rstrip(" ,;:"), parts[1].strip()
        end = "" if first.endswith((".", "!", "?")) else "."
        return f"{first}{end} {second[:1].upper()}{second[1:]}"
    return DASH.sub(", ", sentence)


def repair(text, failures, language=None):
    """The reply with the fixes code can make safely, for the rules it broke: a table written as a list in `language`,
    heading lines and sentences about the exchange dropped, backticks stripped, a dash written as two sentences and an
    unfinished end dropped. Everything else is left for the model.

    Example: repair("**Tasks**\\nOpen it — then press Start.", [Failure("heading", ...), Failure("em_dash", ...)])
    is "Open it. Then press Start."."""
    rules = {failure.rule for failure in failures}
    lines = lines_of(text)
    if RULE_TABLE in rules:
        for start, end in reversed(tables(lines)):
            lines[start : end + 1] = table_list(lines, start, end, language)
    if RULE_HEADING in rules:
        lines = [line for line in lines if not is_heading(line)]
    if RULE_META in rules:
        lines = [
            Line(line.mark, " ".join(part for part in split_sentences(line.body) if not about_exchange(part)))
            for line in lines
        ]
        lines = [line for line in lines if line.body.strip() or not line.mark]
    if RULE_CODE in rules:
        lines = [Line(line.mark, BACKTICKS.sub("", line.body)) for line in lines if not FENCE.match(line.body)]
    if RULE_DASH in rules:
        lines = [
            Line(line.mark, " ".join(undashed(sentence) for sentence in split_sentences(line.body)))
            if DASH.search(line.body)
            else line
            for line in lines
        ]
    if RULE_UNFINISHED in rules:
        tail = unfinished_tail(lines)
        if tail:
            index = max(i for i, line in enumerate(lines) if line.body.strip())
            kept = split_sentences(lines[index].body)[: -len(tail)]
            lines[index] = Line(lines[index].mark, " ".join(kept))
    repaired = "\n".join(line.mark + line.body for line in lines)
    return re.sub(r"\n{3,}", "\n\n", repaired).strip()
