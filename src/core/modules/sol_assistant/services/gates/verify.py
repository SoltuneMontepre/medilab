"""The Verify stage's check of what the model writes against the turn's facts, before the person reads it, sentence by
sentence: what it claims, names and shows. The shape of the reply, its language, length, headings, dashes and dead
ends, is `services/parts/shape.py`'s."""

import json
import logging
import re
from dataclasses import dataclass, field
from datetime import date, timedelta

from odoo.addons.sol_assistant.constants.guide import ANSWERED_WORDS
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
RULE_BUILT = "how_medilab_is_built"
RULE_TERM = "word_corrected"
RULE_UNREAD = "unread_fact"
RULE_LISTED = "rows_repeated"
RULE_WORKING = "thinking_aloud"
RULE_LEAD_IN = "text_before_card"
RULE_COMPARED = "dates_compared"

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
    RULE_BUILT: "It speaks of how MediLab is built or set up, such as its modules, menus or scope.",
    RULE_TERM: "It tells the person their word is not MediLab's: answer what they meant.",
    RULE_UNREAD: "It states a record's status, priority or assignee that no answer of this turn gave, or an amount or "
    "a date that nothing of the conversation gave: read the record first, or say you do not know.",
    RULE_LISTED: "It lists records with their facts that MediLab shows as a list: say only how many there are.",
    RULE_WORKING: "It thinks aloud beside a call, such as what it found or what a record might be.",
    RULE_LEAD_IN: "It writes more than one plain sentence before a change's card, which shows the change itself.",
    RULE_COMPARED: "It says a date is earlier or later than another, which the dates or the answers do not show.",
}
# The rules whose sentences are left out without asking the model again: nothing the person needs is lost with them.
DROPPED = {RULE_CONFIRMED_AGAIN, RULE_ECHO, RULE_FILLER, RULE_LISTED, RULE_WORKING, RULE_LEAD_IN}
# A row of a Markdown table.
TABLE_ROW = re.compile(r"^\s*\|")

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
    r"|\bdatabase\b|\btool[ _]?(?:call|use)s?\b|\barguments?\b|\b(?:records?|ban ghi) (?:is |la |number )?\d+\b",
    re.IGNORECASE,
)
# A tag, such as <working_notes source="resolve">, <thinking> or </plan>: a name and attributes with their values.
TAG_NAME = r"[A-Za-z][\w-]*"
TAG_ATTRIBUTES = r"""(?:\s+[\w-]+=(?:"[^"]*"|'[^']*'))*\s*"""
# Text the model wrapped in a tag, such as MediLab's working notes written back or its own thinking or plan, and a
# tag left alone: never shown nor kept, whatever the tag's name.
TAGGED = re.compile(
    rf"<(?P<tag>{TAG_NAME}){TAG_ATTRIBUTES}>.*?</(?P=tag)\s*>|</?{TAG_NAME}{TAG_ATTRIBUTES}/?>", re.DOTALL
)
# A key of an answer whose number is a record's id, and an id a text names, such as "id 41".
ID_KEY = re.compile(r"(?:^|_)ids?$")
ID_TEXT = re.compile(r"\bids?\s*[:#=]?\s*(\d+)", re.IGNORECASE)
# A whole number of two digits or more written alone, not part of a code, a decimal, a date or a time.
BARE_NUMBER = re.compile(r"(?<![\w.,/:#-])\d{2,}(?![.,/:-]\d|\w)")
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
# A request for detail or steps, compared without accents, which a reply may be longer for.
DETAIL = re.compile(
    r"\b(?:steps?|details?|detailed|explain|in full|how (?:do|can) i|chi tiet|cac buoc|tung buoc|giai thich"
    r"|huong dan|lam (?:the nao|sao))\b"
)
# A request for how to do something, compared without accents, which a reply ends with a next step for.
HOW = re.compile(
    r"\b(?:how (?:do|can|should|to)|where (?:do|can) i|lam (?:the nao|sao|cach nao)|huong dan|cach (?:nao|de))\b"
)
WORDS = re.compile(r"[^\W\d_]+")
# A text that says what the model will do next, compared without accents.
LEAD_IN = re.compile(
    r"\W*(?:i'?ll\b|i will\b|let me\b|i'?m going to\b|first,? i\b|(?:de )?(?:toi|minh|em) (?:se|xin|dang)\b|de (?:toi|minh)\b)"
)
FILLER = re.compile(
    r"let me know|anything else|hope (?:this|that) helps|feel free|happy to help|request is complete"
    r"|ban can gi them|neu ban can them|cho toi biet neu",
)
# The shortest name of a record that a sentence is taken to name.
LISTED_NAME = 4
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
# A sentence that says who a record is for, compared without accents.
ASSIGNEE_CLAIM = re.compile(
    r"\b(?:un)?(?:assigned|claimed)\b|\bnobody (?:has|is)\b|\bno one (?:has|is)\b|\bis (?:already |still )?yours\b"
    r"|\b(?:da|chua|dang)\s+(?:duoc\s+)?(?:giao|nhan)\b|\bchua co (?:ai|nguoi)\b"
)
# A sentence that says what state a record is in, compared without accents.
STATUS_CLAIM = re.compile(
    r"\b(?:is|are|was|were|s|stays?|remains?)\s+(?:already\s+|still\s+|now\s+|currently\s+|not\s+(?:yet\s+)?)?"
    r"(?:open|confirmed|unconfirmed|approved|signed|cancell?ed|done|finished|completed|started|in progress|pending"
    r"|waiting|draft|sent|paid|unpaid|received|ready|closed|on hold|rejected|expired|delivered|collected)\b"
    r"|\b(?:da|dang|chua|van)\s+(?:duoc\s+)?(?:xac nhan|duyet|ky|huy|hoan thanh|dong|gui|thanh toan|bat dau|cho)\b"
)
# The fields of an answer that say who a record is for, or what state it is in.
ASSIGNEE_FIELDS = re.compile(
    r'"(?:assignee|assigned_[a-z_]*|claim|responsible|in_my_queue|is_yours|you_may_claim)"\s*:'
)
STATUS_FIELDS = re.compile(r'"[a-z_]*(?:status|state)[a-z_]*"\s*:')
# A sentence that says a record is a priority one, compared without accents, and one that says it is not.
PRIORITY_CLAIM = re.compile(
    r"\b(?:is|s|was|are|as)\s+(?:a\s+|an\s+)?(?:already\s+|now\s+)?(?:priority|urgent)\b|\bpriority order\b"
    r"|\b(?:la|duoc)\s+(?:mot\s+)?(?:don\s+)?(?:uu tien|khan)\b|\bdon uu tien\b"
)
NOT_PRIORITY = re.compile(
    r"\b(?:not|no|isn'?t|wasn'?t|never|khong|chua)\b(?:\W+\w+){0,3}?\W+(?:priority|urgent|uu tien)\b"
)
# The fields of an answer that say a record is a priority one: a priority set to true or to a value other than normal.
PRIORITY_FIELDS = re.compile(r'"[a-z_]*priority[a-z_]*"\s*:\s*(?:true|"(?!normal")[^"]+")')
# A sentence of the model thinking aloud beside a call, compared without accents: what it found, will do or supposes.
WORKING = re.compile(
    r"\bi (?:found|see|checked|looked|need to|should|will|am going to)\b|\bi'(?:ll|m going to)\b|\blet me\b"
    r"|\b(?:might|could) be\b|\bmay be (?:different|another|the|a)\b|\bperhaps\b|\bmaybe\b|\bi think\b"
    r"|\bso there (?:is|are) no\b|\b(?:toi|minh|em) (?:da )?(?:tim thay|thay|kiem tra|can|se|nghi)\b"
    r"|\bco (?:the|le) (?:la|khac)\b|\bde (?:toi|minh|em)\b|\bvay (?:thi )?khong co\b"
)
# A sentence that says it does not know or supposes, which states nothing, compared without accents.
UNSURE = re.compile(
    r"\b(?:don'?t|do not|can'?t|cannot|could not|couldn'?t) (?:know|tell|see|find)\b|\bwhether\b|\bnot sure\b|\bif\b"
    r"|\bonce\b|\bwhen\b|\bafter\b|\buntil\b|\bkhong (?:biet|ro|thay|tim thay)\b|\bchua (?:ro|biet)\b|\bneu\b|\bkhi\b"
    r"|\bhay khong\b"
)
# An amount of money, such as 1.500.000 đ or $20.
AMOUNT = re.compile(r"[$₫]\s?(\d[\d.,]*)|\b(\d[\d.,]*)\s?(?:vnd|vnđ|đ|₫|dong|đồng|usd|\$)(?!\w)", re.IGNORECASE)
NUMBER = re.compile(r"\d+(?:[.,]\d+)*")
# A day as it is written, compared without accents: 15/12, 5/1/2027, 15 Dec, Dec 15, ngay 15 thang 12, or stored.
MONTHS = ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec")
DAY_MONTH = re.compile(r"\b(\d{1,2})/(\d{1,2})/\d{2,4}\b|\b(\d{2})/(\d{2})\b|\bngay (\d{1,2}) thang (\d{1,2})\b")
DAY_NAMED = re.compile(rf"\b(\d{{1,2}}) ({'|'.join(MONTHS)})[a-z]*\b|\b({'|'.join(MONTHS)})[a-z]* (\d{{1,2}})\b")
STORED_DAY = re.compile(r"\b\d{4}-(\d{2})-(\d{2})(t)?")
LIST_MARK = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+")
# A sentence that says one day is earlier or later than another, compared without accents, and one that says earlier.
COMPARED = re.compile(r"\b(?:earlier|later|sooner) than\b|\bahead of\b|\b(?:som|muon|tre) hon\b")
EARLIER = re.compile(r"\b(?:earlier|sooner) than\b|\bahead of\b|\bsom hon\b")
# The fields of an answer that say a record is early or late.
COMPARED_FIELDS = re.compile(r'"[a-z_]*(?:late|early|earlier|later|ahead|behind|overdue|at_risk)[a-z_]*"\s*:\s*true')


@dataclass
class Facts:
    """What the turn knows, which a text is held to: the request, whether a change of the turn is done, the
    operations' names, and the names and codes the conversation gave."""

    request: str = ""
    language: str | None = None
    # The language of the person's interface, for a message too short to tell.
    interface_language: str | None = None
    administrator: bool = False
    changed: bool = False
    operations: set = field(default_factory=set)
    # The operations the turn called.
    called: set = field(default_factory=set)
    known: list = field(default_factory=list)
    # The ids of the records the conversation gave, and the numbers it gave that are no id, each as its digits.
    ids: set = field(default_factory=set)
    numbers: set = field(default_factory=set)
    # The answers of this turn's operations, as JSON, which a record's status or assignee is taken from.
    read: list = field(default_factory=list)
    # The records the turn shows as a list with their facts, each as its code, or its name when it has none.
    listed: set = field(default_factory=set)

    def list_shown(self, shown):
        """Remember the chips an answer shows with their facts, which the text need not list again."""
        for chip in shown:
            if chip.get("facts") or chip.get("flag"):
                self.listed.add(("code", code_key(chip["code"])) if chip.get("code") else ("name", fold(chip["name"])))

    def names_listed(self, sentence):
        """How many of the records the turn shows as a list with their facts a sentence names."""
        key, folded = code_key(sentence), fold(sentence)
        return sum(
            1
            for kind, value in self.listed
            if value and (value in key if kind == "code" else len(value) >= LISTED_NAME and value in folded)
        )

    @property
    def asked_detail(self):
        """Whether the person asked for detail or steps."""
        return bool(DETAIL.search(fold(self.request)))

    @property
    def asked_steps(self):
        """Whether the person asked how to do something."""
        return bool(HOW.search(fold(self.request)))

    def learn(self, text):
        """Remember the names and codes in a text the conversation gave, such as an answer's data."""
        if text:
            self.known.append(fold(text))
            self.known.append(code_key(text))
            self.learn_numbers(text)

    def learn_numbers(self, text):
        """Remember the ids and the other numbers of a text the conversation gave: an answer's, by the key that holds
        each, or a note's, where an id follows the word id."""
        try:
            data = json.loads(text)
        except ValueError:
            data = None
        if not isinstance(data, (dict, list)):
            named = set(ID_TEXT.findall(text))
            self.ids |= named
            self.numbers |= set(re.findall(r"\d+", ID_TEXT.sub(" ", text)))
            return
        stack = [("", data)]
        while stack:
            key, value = stack.pop()
            if isinstance(value, dict):
                stack += [(str(inner), item) for inner, item in value.items()]
            elif isinstance(value, list):
                stack += [(key, item) for item in value]
            elif isinstance(value, int) and not isinstance(value, bool) and ID_KEY.search(key):
                self.ids.add(str(value))
            elif isinstance(value, (int, float, str)) and not isinstance(value, bool):
                self.numbers |= set(re.findall(r"\d+", str(value)))

    def shows_id(self, sentence):
        """Whether a sentence writes a record's id as a number, which neither the person nor any record gave as
        anything else."""
        request = set(re.findall(r"\d+", self.request))
        return any(
            number in self.ids and number not in self.numbers and number not in request
            for number in BARE_NUMBER.findall(sentence)
        )

    def answered(self, text):
        """Remember an answer of this turn's operations, which the conversation gave too."""
        self.read.append(text)
        self.learn(text)

    def read_fields(self, fields):
        """Whether an answer of this turn gave one of the fields."""
        return any(fields.search(text) for text in self.read)

    def knows_amount(self, amount):
        value = digits(amount)
        return any(digits(number) == value for text in self.given for number in NUMBER.findall(text))

    def knows_day(self, day):
        return day in days_in(self.given, stored=True)

    @property
    def given(self):
        """The texts the conversation gave, with the person's request."""
        return [fold(self.request), *self.known]

    def knows_name(self, name):
        folded = fold(name)
        return any(folded in known for known in self.known)

    def knows_code(self, code):
        key = code_key(code)
        return any(key in known for known in self.known)


def broken_rules(sentence, facts, first=False, last=False, calling=False):
    """The rules a sentence of the model breaks; `calling` when the text is written beside a call."""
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
    if TECHNICAL.search(folded) or operations or facts.shows_id(sentence):
        rules.append(RULE_TECHNICAL)
    if STORED_DATE.search(sentence):
        rules.append(RULE_STORED_DATE)
    if not facts.administrator and BUILT.search(folded):
        rules.append(RULE_BUILT)
    if TERM.search(folded):
        rules.append(RULE_TERM)
    if sentence.rstrip(" *_)").endswith("?"):
        rules.append(RULE_QUESTION)
    if RULE_CONFIRMED_AGAIN not in rules and RULE_UNCONFIRMED not in rules and unread(sentence, folded, facts):
        rules.append(RULE_UNREAD)
    if first and repeats(sentence, facts.request):
        rules.append(RULE_ECHO)
    if last and FILLER.search(folded):
        rules.append(RULE_FILLER)
    if calling and WORKING.search(folded):
        rules.append(RULE_WORKING)
    if compared_wrongly(folded, facts):
        rules.append(RULE_COMPARED)
    return rules


def compared_wrongly(folded, facts):
    """Whether a sentence says one day is earlier or later than another while the two days it writes are the other
    way round, or, writing fewer than two, while no answer of this turn said so."""
    if not COMPARED.search(folded) or UNSURE.search(folded):
        return False
    days = days_ordered(folded)
    if len(days) < 2:
        return not facts.read_fields(COMPARED_FIELDS)
    (first_day, first_month), (second_day, second_month) = days[:2]
    # A month more than six months before the other is of the next year, such as January after December.
    first = (first_month + (12 if second_month - first_month > 6 else 0), first_day)
    second = (second_month + (12 if first_month - second_month > 6 else 0), second_day)
    return first >= second if EARLIER.search(folded) else first <= second


def days_ordered(folded):
    """The days a folded sentence writes, as day and month, in the order it writes them."""
    found = [(match.start(), *(int(part) for part in match.groups() if part)) for match in DAY_MONTH.finditer(folded)]
    found += [
        (match.start(), int(match.group(1) or match.group(4)), MONTHS.index(match.group(2) or match.group(3)) + 1)
        for match in DAY_NAMED.finditer(folded)
    ]
    return [(day, month) for _start, day, month in sorted(found)]


def unread(sentence, folded, facts):
    """Whether a sentence states a record's status, priority or assignee that no answer of this turn gave, or an
    amount or a day that nothing of the conversation gave."""
    if UNSURE.search(folded):
        return False
    if ASSIGNEE_CLAIM.search(folded) and not facts.read_fields(ASSIGNEE_FIELDS):
        return True
    if STATUS_CLAIM.search(folded) and not facts.read_fields(STATUS_FIELDS):
        return True
    if PRIORITY_CLAIM.search(folded) and not NOT_PRIORITY.search(folded) and not facts.read_fields(PRIORITY_FIELDS):
        return True
    if any(not facts.knows_amount(first or second) for first, second in AMOUNT.findall(sentence)):
        return True
    return any(not facts.knows_day(day) for day in days_in([folded]))


def digits(number):
    """A number's digits without separators or zero decimals, such as 1500000 for 1.500.000 or 1500000.0."""
    return re.sub(r"[.,]0{1,2}$", "", number).replace(".", "").replace(",", "").lstrip("0")


def days_in(texts, stored=False):
    """The days, as day and month, that folded texts write; with stored, also those stored as 2026-12-15, where a
    stored time may fall on the day before or after in the person's time zone."""
    days = set()
    for text in texts:
        for match in DAY_MONTH.finditer(text):
            day, month = (int(part) for part in match.groups() if part)
            days.add((day, month))
        for match in DAY_NAMED.finditer(text):
            day = int(match.group(1) or match.group(4))
            days.add((day, MONTHS.index(match.group(2) or match.group(3)) + 1))
        for month, day, time in STORED_DAY.findall(text) if stored else ():
            for shift in (-1, 0, 1) if time else (0,):
                near = date(2000, int(month), int(day)) + timedelta(days=shift)
                days.add((near.day, near.month))
    return {(day, month) for day, month in days if 1 <= day <= 31 and 1 <= month <= 12}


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


def checked(text, facts, kept_rules=(), calling=False, carding=False):
    """The rules the text breaks, and the text without what the model wrapped in a tag, such as MediLab's working
    notes, and the sentences that break one, other than `kept_rules`. Once an answer shows records as a list with
    their facts, a list item or a table row that names one of them, or a sentence that names two or more, is left out:
    the lead sentence with their count stays. Beside a call, `calling`, a sentence thinking aloud is left out; before
    a change's card, `carding`, all of the text is, unless what is kept of it is one sentence of prose."""
    broken, kept = kept_text(text, facts, kept_rules, calling)
    lines = sentences(kept)
    if carding and (sum(len(parts) for _mark, parts in lines) > 1 or any(mark for mark, _parts in lines)):
        return sorted({*broken, RULE_LEAD_IN}), ""
    return broken, kept


def kept_text(text, facts, kept_rules, calling):
    """The rules the text breaks, and the text without what is left out, as checked() says."""
    lines = sentences(TAGGED.sub("", text))
    said = [sentence for _mark, parts in lines for sentence in parts]
    broken = set()
    kept_lines = []
    for mark, parts in lines:
        kept = []
        # A list item or a table row repeats a record the list shows; a sentence of prose, two or more of them.
        row = bool(mark) or bool(parts and TABLE_ROW.match(parts[0]))
        for sentence in parts:
            rules = broken_rules(sentence, facts, first=sentence is said[0], last=sentence is said[-1], calling=calling)
            if facts.names_listed(sentence) >= (1 if row else 2):
                rules.append(RULE_LISTED)
            broken.update(rules)
            if not set(rules) - set(kept_rules):
                kept.append(sentence)
        if kept or not parts:
            kept_lines.append(mark + " ".join(kept))
    return sorted(broken), "\n".join(kept_lines).strip()


def answers_already(text):
    """Whether a text written with a look-up is an answer, not a lead-in to it, which says what the model will do."""
    return len(WORDS.findall(text or "")) >= ANSWERED_WORDS and not LEAD_IN.match(fold(text))


def log_failure(rules, attempt):
    """Keep the rules a text broke, never the text."""
    _logger.info("Assistant reply check, attempt %s, broke: %s", attempt, ", ".join(rules))
