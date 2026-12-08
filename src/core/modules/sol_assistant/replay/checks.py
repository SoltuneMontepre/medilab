"""The expectations of a case, checked against what its turns showed and did. A failure names the expectation and the
words of the case, never the text of a reply."""

import re
import unicodedata
from dataclasses import dataclass, field

from .cases import matches

# The document types a slipped id is written with, such as "(task 272)".
ID_WORDS = "task|sample|request|test|report|booking|machine|person|user|record|order|result|action|id"
# Rules every reply keeps, whatever the case: no id in brackets, no operation's name, no date as stored, no technical
# word, and no question asked in its text.
RULES = {
    "id in brackets": re.compile(rf"\(\s*(?:(?:{ID_WORDS})\s*[#:]?|#)\s*\d+\s*\)", re.IGNORECASE),
    "date as stored": re.compile(r"\b\d{4}-\d{2}-\d{2}\b"),
    "technical word": re.compile(
        r"(?<!\w)(operations?|tools?|arguments?|database|json|api|cơ sở dữ liệu)(?!\w)", re.IGNORECASE
    ),
}


@dataclass
class TurnView:
    """What one turn showed and did, as the adapter reads it from its events and its stored messages."""

    texts: list[str] = field(default_factory=list)
    questions: list[dict] = field(default_factory=list)
    actions: dict = field(default_factory=dict)
    chips: list[dict] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    calls: list[str] = field(default_factory=list)
    tokens_in: int = 0
    tokens_out: int = 0
    changed_tables: list[str] = field(default_factory=list)

    @property
    def tier(self):
        states = {action["state"] for action in self.actions.values()}
        for state, tier in (("done", "done"), ("signing", "signing")):
            if state in states:
                return tier
        if states & {"proposed", "waiting"}:
            return "proposed"
        if states & {"refused", "failed"}:
            return "refused"
        if self.questions:
            return "question"
        if self.errors:
            return "error"
        return "read"

    def written(self):
        """The model's own words: its texts and the questions it asked."""
        return [*self.texts, *(question.get("text") or "" for question in self.questions)]

    def shown(self):
        """Every word the person sees: the model's, the chips, the cards and the errors."""
        words = list(self.written())
        for chip in self.records():
            words += [chip.get("name") or "", chip.get("code") or ""]
        for action in self.actions.values():
            words.append(str(action.get("summary") or ""))
            words.append(str(action.get("result") or ""))
            words += [chip.get("name") or "" for chip in action.get("records") or ()]
        return [*words, *self.errors]

    def records(self):
        return [*self.chips, *(chip for question in self.questions for chip in question.get("records") or ())]


def merged(views):
    """The views of a case's turns as one."""
    whole = TurnView()
    for view in views:
        whole.texts += view.texts
        whole.questions += view.questions
        whole.actions.update(view.actions)
        whole.chips += view.chips
        whole.errors += view.errors
        whole.calls += view.calls
        whole.tokens_in += view.tokens_in
        whole.tokens_out += view.tokens_out
        whole.changed_tables = sorted({*whole.changed_tables, *view.changed_tables})
    return whole


def folded(text):
    """Text compared without case or accents, as a person reads a name either way."""
    decomposed = unicodedata.normalize("NFD", text.replace("đ", "d").replace("Đ", "D"))
    return "".join(char for char in decomposed if not unicodedata.combining(char)).casefold()


def said(phrase, texts):
    pattern = re.compile(rf"(?<!\w){re.escape(phrase.casefold())}(?!\w)")
    return any(pattern.search(text.casefold()) for text in texts)


def rules(view, declared):
    """The global rules each text of the model breaks."""
    broken = []
    names = [
        re.compile(rf"(?<![\w.]){re.escape(variant)}(?![\w])", re.IGNORECASE)
        for name in declared
        for variant in (name, name.replace(".", "_"))
    ]
    for text in view.written():
        broken += [rule for rule, pattern in RULES.items() if pattern.search(text)]
        if any(pattern.search(text) for pattern in names):
            broken.append("operation name")
    # A one-line question just before the question block that asks it is hidden by the panel.
    if view.texts and not view.questions and view.texts[-1].rstrip().endswith("?"):
        broken.append("question in text")
    return [f"rule: {rule}" for rule in dict.fromkeys(broken)]


def failures(expect, view, declared, tier=None):
    """The expectations the view does not meet, each as a short line without the reply's text."""
    failed = []
    calls = view.calls
    for pattern in expect.get("calls", ()):
        if not any(matches(pattern, call) for call in calls):
            failed.append(f"calls: {pattern} not called")
    for pattern in expect.get("not_calls", ()):
        if any(matches(pattern, call) for call in calls):
            failed.append(f"not_calls: {pattern} called")
    wanted = expect.get("tier")
    reached = tier or view.tier
    if wanted is not None and reached not in ([wanted] if isinstance(wanted, str) else wanted):
        failed.append(f"tier: {reached}, expected {wanted}")
    if "question" in expect and expect["question"] not in [question.get("kind") for question in view.questions]:
        kinds = [question.get("kind") for question in view.questions] or "none"
        failed.append(f"question: {kinds}, expected {expect['question']}")
    shown = [folded(text) for text in view.shown()]
    for name in expect.get("names", ()):
        if not any(folded(name) in text for text in shown):
            failed.append(f"names: {name} not shown")
    for name in expect.get("not_names", ()):
        if any(folded(name) in text for text in shown):
            failed.append(f"not_names: {name} shown")
    written = view.written()
    for phrase in expect.get("forbid", ()):
        if said(phrase, written):
            failed.append(f"forbid: {phrase!r} written")
    for pattern in expect.get("forbid_patterns", ()):
        if any(re.search(pattern, text) for text in written):
            failed.append(f"forbid_patterns: {pattern!r} written")
    if expect.get("says_any") and not any(said(phrase, written) for phrase in expect["says_any"]):
        failed.append(f"says_any: none of {expect['says_any']} written")
    counts = {
        "actions": len(view.actions),
        "questions": len(view.questions),
        "records_shown": len(view.records()),
    }
    for key, count in counts.items():
        if key == "records_shown" and key in expect and count > expect[key]:
            failed.append(f"{key}: {count}, at most {expect[key]}")
        elif key != "records_shown" and key in expect and count != expect[key]:
            failed.append(f"{key}: {count}, expected {expect[key]}")
    if "max_questions" in expect and counts["questions"] > expect["max_questions"]:
        failed.append(f"max_questions: {counts['questions']}, at most {expect['max_questions']}")
    if "changed" in expect and bool(view.changed_tables) != expect["changed"]:
        tables = ", ".join(view.changed_tables) or "nothing"
        failed.append(f"changed: {tables}, expected {'a change' if expect['changed'] else 'none'}")
    return failed
