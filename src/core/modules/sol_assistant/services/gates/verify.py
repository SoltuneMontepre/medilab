"""The Verify stage's check of what the model writes, before the person reads it: a text is held to the turn's facts,
sentence by sentence. A text that breaks a rule is sent back to the model once; what still breaks one is left out."""

import logging
import re
from dataclasses import dataclass, field

from odoo.addons.sol_assistant.constants.guide import ANSWERED_WORDS, HELP_OPERATIONS, HELP_WORDS, LIST_ITEMS
from odoo.addons.sol_assistant.services.language import LANGUAGE_NAMES, language_of
from odoo.addons.sol_assistant.services.lookup import code_key, fold

_logger = logging.getLogger(__name__)

# The rules a text is held to, named as the log keeps them.
RULE_UNCONFIRMED = "unconfirmed_change"
RULE_CONFIRMED_AGAIN = "change_confirmed_again"
RULE_UNKNOWN_NAME = "unknown_name"
RULE_TECHNICAL = "technical_word"
RULE_STORED_DATE = "stored_date"
RULE_QUESTION = "question_in_text"
RULE_ECHO = "request_repeated"
RULE_FILLER = "closing_filler"
RULE_LANGUAGE = "other_language"
RULE_BUILT = "how_medilab_is_built"
RULE_TERM = "word_corrected"
RULE_LONG = "too_long"
RULE_HEADING = "heading"
RULE_DEAD_END = "cannot_without_way"

# What the model is told of each rule its text broke, when it is asked to write it again.
RULE_NOTES = {
    RULE_UNCONFIRMED: "It says something was created, changed, assigned or done, which no answer says.",
    RULE_CONFIRMED_AGAIN: "It says again that a change was made, which MediLab said to the person.",
    RULE_UNKNOWN_NAME: "It names a person or a code that no answer, record or message of the conversation gave.",
    RULE_TECHNICAL: "It shows an id, the name of an operation or a technical word.",
    RULE_STORED_DATE: "It writes a date as it is stored, such as 2026-12-10, not as the person reads it.",
    RULE_QUESTION: "It asks a question in its text; ask with question_ask, or not at all.",
    RULE_ECHO: "It repeats the person's request back.",
    RULE_FILLER: 'It ends with a closing line, such as "Let me know if you need anything else".',
    RULE_LANGUAGE: "It is written in another language than the person's message: write it in {language}.",
    RULE_BUILT: "It speaks of how MediLab is built or set up, such as its modules, menus or scope.",
    RULE_TERM: "It tells the person their word is not MediLab's: answer what they meant.",
    RULE_LONG: f"It is too long: answer in two or three sentences, at most {HELP_WORDS} words, with at most "
    f"{LIST_ITEMS} list items of one line, and offer the rest with question_ask.",
    RULE_HEADING: "It has a heading.",
    RULE_DEAD_END: "It says you cannot do something without showing where the person does it: call guide_where.",
}
# The rules whose sentences are left out without asking the model again: nothing the person needs is lost with them.
DROPPED = {RULE_CONFIRMED_AGAIN, RULE_ECHO, RULE_FILLER, RULE_HEADING}
RETRY_NOTE = "Your last reply broke these rules, so it was not shown:\n{rules}\nWrite it again without them."
# What the model is told instead of writing again when it said it cannot do something.
DEAD_END_NOTE = (
    "Your last reply said you cannot do what I asked, so it was not shown. Do not write it again: call guide_where now "
    "with the document type, the record when there is one, and my words, and write nothing."
)

CHANGE_WORDS = (
    "created|assigned|reassigned|changed|updated|claimed|started|finished|completed|cancell?ed|booked|approved|signed"
)
UNCONFIRMED = [
    re.compile(rf"\b(?:i|we)(?:'ve| have)?\s+(?:just\s+|now\s+|already\s+)?(?:{CHANGE_WORDS})\b", re.IGNORECASE),
    re.compile(rf"\b(?:has|have)\s+(?:now\s+|just\s+)?been\s+(?:successfully\s+)?(?:{CHANGE_WORDS})\b", re.IGNORECASE),
    re.compile(rf"\b(?:{CHANGE_WORDS})\s+successfully\b|\bsuccessfully\s+(?:{CHANGE_WORDS})\b", re.IGNORECASE),
    re.compile(rf"^\W*(?:task\s+)?(?:{CHANGE_WORDS}|done)\W*$", re.IGNORECASE),
]
# Once a change of the turn is made, any sentence that says a change was made, which MediLab said itself.
MADE = re.compile(
    rf"\b(?:is|was|are|were|been|now)\s+(?:now\s+|just\s+|successfully\s+)?(?:{CHANGE_WORDS}|done)\b", re.IGNORECASE
)
MADE_FOLDED = re.compile(r"\bda\s+(?:duoc\s+)?(?:tao|giao|cap nhat|nhan|bat dau|hoan thanh|huy|dat|duyet|ky)\b")
# The same in Vietnamese, compared without accents: "tôi đã tạo", "đã được giao thành công".
UNCONFIRMED_FOLDED = [
    re.compile(r"\b(?:toi|minh|em)\s+da\s+(?:tao|giao|doi|cap nhat|nhan|bat dau|hoan thanh|huy|dat|duyet|ky)\b"),
    re.compile(r"\bda\s+(?:duoc\s+)?(?:tao|giao|cap nhat|huy|dat|duyet|ky)\s+(?:xong|thanh cong)\b"),
]
TECHNICAL = re.compile(
    r"\(\s*(?:id|task|record)\s*(?:id)?\s*[:#]?\s*\d+\s*\)|\bid\s*[:#=]\s*\d+|\bsuggested_id\b|\bjson\b|\bapi\b"
    r"|\bdatabase\b|\btool[ _]?(?:call|use)s?\b|\barguments?\b",
    re.IGNORECASE,
)
STORED_DATE = re.compile(r"\b\d{4}-\d{2}-\d{2}\b")
# How MediLab is built or set up, compared without accents, which only an administrator asks about.
BUILT = re.compile(
    r"\bmodules?\b|\bmo-?dun\b|\bphan he\b|out of scope|ngoai pham vi|\bmenus? (?:is |are |were )?hidden"
    r"|hidden menus?|\ban menu\b|\bmenu (?:bi |dang )?an\b"
)
# The person's word said not to be MediLab's, compared without accents.
TERM = re.compile(
    r"not (?:a|the) medilab term|isn'?t (?:a |the )?medilab(?:'s)? term|not what medilab calls"
    r"|khong phai (?:la )?(?:thuat ngu|tu ngu|ten goi)(?: cua| trong)? medilab"
)
HEADING = re.compile(r"^\s*#{1,6}\s")
# The assistant saying it cannot do something, compared without accents.
CANNOT = re.compile(
    r"\b(?:i|we)(?: really)? (?:can[’']?t|cannot|am not able to|am unable to)\b|\bi[’']?m (?:not able|unable) to\b"
    r"|\b(?:has|have) no (?:feature|function|way|option) to\b|\bdoes(?:n[’']?t| not) (?:support|allow)\b"
    r"|\b(?:toi|minh|em|tro ly) (?:khong|chua) (?:the|co quyen)\b|\bkhong co (?:tinh nang|chuc nang|cach)\b"
)
# The operation whose guide block shows where the person does what the assistant cannot.
GUIDE_WHERE = "guide.where"
# A request for detail or steps, compared without accents, which a help answer may be longer for.
DETAIL = re.compile(
    r"\b(?:steps?|details?|detailed|explain|in full|how (?:do|can) i|chi tiet|cac buoc|tung buoc|giai thich"
    r"|huong dan|lam (?:the nao|sao))\b"
)
# An em dash joining two clauses, which is written as two sentences.
DASH = re.compile(r"\s*—\s*(\w)")
WORDS = re.compile(r"[^\W\d_]+")
# A text that says what the model will do next, compared without accents.
LEAD_IN = re.compile(
    r"\W*(?:i'?ll\b|i will\b|let me\b|i'?m going to\b|first,? i\b|(?:de )?(?:toi|minh|em) (?:se|xin|dang)\b|de (?:toi|minh)\b)"
)
FILLER = re.compile(
    r"let me know|anything else|hope (?:this|that) helps|feel free|happy to help|request is complete"
    r"|ban can gi them|neu ban can them|cho toi biet neu",
)
# A code as MediLab writes them: capitals and digits, such as TR-2026-0001.
CODE = re.compile(r"\b(?=[A-Z0-9\-/]*\d)(?=[A-Z0-9\-/]*[A-Z])[A-Z][A-Z0-9]*(?:[-/][A-Z0-9]+)+\b")
# A person's name as it is written in Vietnamese: a family name, then one to four more capitalised words.
FAMILIES = {
    "nguyen",
    "tran",
    "le",
    "pham",
    "hoang",
    "huynh",
    "phan",
    "vu",
    "vo",
    "dang",
    "bui",
    "do",
    "ho",
    "ngo",
    "duong",
    "ly",
    "dinh",
    "trinh",
    "truong",
    "mai",
    "cao",
    "lam",
    "luong",
}
NAME = re.compile(r"\b([A-ZĐ][\wÀ-ỹ]*(?:\s+[A-ZĐ][\wÀ-ỹ]*){1,4})")
SENTENCE_END = re.compile(r"(?<=[.!?])\s+")
LIST_MARK = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+")


@dataclass
class Facts:
    """What the turn knows, which a text is held to: the request, whether a change of the turn is done, the
    operations' names, and the names and codes the conversation gave."""

    request: str = ""
    language: str | None = None
    administrator: bool = False
    changed: bool = False
    operations: set = field(default_factory=set)
    # The operations the turn called.
    called: set = field(default_factory=set)
    known: list = field(default_factory=list)

    @property
    def short(self):
        """Whether the reply must be short: a help answer to a request that asks for no detail or steps."""
        return self.called <= HELP_OPERATIONS and not DETAIL.search(fold(self.request))

    def learn(self, text):
        """Remember the names and codes in a text the conversation gave, such as an answer's data."""
        if text:
            self.known.append(fold(text))
            self.known.append(code_key(text))

    def knows_name(self, name):
        folded = fold(name)
        return any(folded in known for known in self.known)

    def knows_code(self, code):
        key = code_key(code)
        return any(key in known for known in self.known)


def broken_rules(sentence, facts, first=False, last=False):
    """The rules a sentence of the model breaks."""
    rules = []
    folded = fold(sentence)
    claimed = any(pattern.search(sentence) for pattern in UNCONFIRMED) or any(
        pattern.search(folded) for pattern in UNCONFIRMED_FOLDED
    )
    if facts.changed and (claimed or MADE.search(sentence) or MADE_FOLDED.search(folded)):
        rules.append(RULE_CONFIRMED_AGAIN)
    elif claimed:
        rules.append(RULE_UNCONFIRMED)
    unknown_name = any(not facts.knows_name(name) for name in people_named(sentence))
    if unknown_name or any(not facts.knows_code(code) for code in CODE.findall(sentence)):
        rules.append(RULE_UNKNOWN_NAME)
    operations = any(re.search(rf"\b{re.escape(name)}\b", sentence, re.IGNORECASE) for name in facts.operations)
    if TECHNICAL.search(sentence) or operations:
        rules.append(RULE_TECHNICAL)
    if STORED_DATE.search(sentence):
        rules.append(RULE_STORED_DATE)
    if not facts.administrator and BUILT.search(folded):
        rules.append(RULE_BUILT)
    if TERM.search(folded):
        rules.append(RULE_TERM)
    if HEADING.match(sentence):
        rules.append(RULE_HEADING)
    if sentence.rstrip(" *_)").endswith("?"):
        rules.append(RULE_QUESTION)
    if first and repeats(sentence, facts.request):
        rules.append(RULE_ECHO)
    if last and FILLER.search(folded):
        rules.append(RULE_FILLER)
    return rules


def people_named(sentence):
    """The people's names in a sentence: each run of capitalised words from a family name on, of two words or more."""
    names = []
    for match in NAME.finditer(sentence):
        words = match.group(1).split()
        start = next((index for index, word in enumerate(words) if fold(word) in FAMILIES), len(words))
        if len(words) - start >= 2:
            names.append(" ".join(words[start:]))
    return names


def repeats(sentence, request):
    """Whether a sentence is the person's request said back: most of its words, and little else."""
    asked = set(re.findall(r"\w+", fold(request)))
    said = set(re.findall(r"\w+", fold(sentence)))
    if len(asked) < 4 or not said:
        return False
    return len(asked & said) >= 0.8 * len(asked) and len(said) <= 1.5 * len(asked)


def sentences(text):
    """The text's lines, each as its list mark and its sentences."""
    lines = []
    for line in text.split("\n"):
        mark = LIST_MARK.match(line)
        body = line[mark.end() :] if mark else line
        lines.append((mark.group(0) if mark else "", [part for part in SENTENCE_END.split(body) if part.strip()]))
    return lines


def checked(text, facts):
    """The rules the text breaks, and the text without the sentences that break one. A text in another language than
    the person's message, too long, or saying the assistant cannot do something without the turn showing where the
    person does it, breaks a rule as a whole, and is kept whole."""
    lines = sentences(text)
    items = sum(1 for mark, _parts in lines if mark)
    said = [sentence for _mark, parts in lines for sentence in parts]
    broken = set()
    kept_lines = []
    for mark, parts in lines:
        kept = []
        for sentence in parts:
            rules = broken_rules(sentence, facts, first=sentence is said[0], last=sentence is said[-1])
            broken.update(rules)
            if not rules:
                kept.append(sentence)
        if kept or not parts:
            kept_lines.append(mark + " ".join(kept))
    written = language_of(text)
    if facts.language and written and written != facts.language:
        broken.add(RULE_LANGUAGE)
    if items > LIST_ITEMS or (facts.short and len(WORDS.findall(text)) > HELP_WORDS):
        broken.add(RULE_LONG)
    if GUIDE_WHERE not in facts.called and CANNOT.search(fold(text)):
        broken.add(RULE_DEAD_END)
    return sorted(broken), "\n".join(kept_lines).strip()


def answers_already(text):
    """Whether a text written with a look-up is an answer, not a lead-in to it, which says what the model will do."""
    return len(WORDS.findall(text or "")) >= ANSWERED_WORDS and not LEAD_IN.match(fold(text))


def undashed(text):
    """The text with each em dash that joins two clauses written as the end of a sentence."""
    return DASH.sub(lambda match: ". " + match.group(1).upper(), text)


def retry_note(rules, language=None):
    """What the model is told when its text is sent back: to call guide_where when it said it cannot do something."""
    if RULE_DEAD_END in rules:
        return DEAD_END_NOTE
    notes = [RULE_NOTES[rule].format(language=LANGUAGE_NAMES.get(language, "")) for rule in rules]
    return RETRY_NOTE.format(rules="\n".join(f"- {note}" for note in notes))


def log_failure(rules, attempt):
    """Keep the rules a text broke, never the text."""
    _logger.info("Assistant reply check, attempt %s, broke: %s", attempt, ", ".join(rules))
