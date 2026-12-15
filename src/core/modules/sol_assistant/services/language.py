"""The language a text is written in, Vietnamese or English, told simply: by the share of its words with Vietnamese
letters or tone marks, or, for Vietnamese typed without them, by its common words and its syllables. Codes and numbers,
such as S00055, are not words of either."""

import re

from odoo.addons.sol_assistant.services.lookup import fold

VIETNAMESE = "vi"
ENGLISH = "en"
LANGUAGE_NAMES = {VIETNAMESE: "Vietnamese", ENGLISH: "English"}
# The interface language of each language a text is written in.
INTERFACE_LANGUAGES = {VIETNAMESE: "vi_VN", ENGLISH: "en_US"}

MARKED = re.compile(r"[ăâđêôơưàáảãạằắẳẵặầấẩẫậèéẻẽẹềếểễệìíỉĩịòóỏõọồốổỗộờớởỡợùúủũụừứửữựỳýỷỹỵ]")
WORD = re.compile(r"[^\W\d_]+")
# A code or a number, such as S00055, YC.26.12.0074 or 12/12: anything between spaces with a digit.
CODE = re.compile(r"\S*\d\S*")
# A Vietnamese syllable written without its marks: an English word rarely is one.
SYLLABLE = re.compile(r"^(?:ngh|ng|nh|ch|gh|gi|kh|ph|qu|th|tr|[bcdghklmnpqrstvx])?[aeiouy]{1,3}(?:ch|ng|nh|[cmnpt])?$")
# Vietnamese words typed without their marks that English rarely writes.
COMMON = {
    "khong",
    "gi",
    "cua",
    "nhung",
    "duoc",
    "toi",
    "minh",
    "nao",
    "nay",
    "voi",
    "cac",
    "mot",
    "hom",
    "viec",
    "lam",
    "sao",
    "vay",
    "giup",
    "xem",
    "ngay",
    "phai",
    "bao",
    "nhieu",
    "dau",
    "roi",
    "chua",
    "la",
    "yeu",
    "cau",
    "phieu",
    "nhiem",
    "vu",
}
# The shares of words with marks from which a text is Vietnamese, and under which it is English.
VIETNAMESE_SHARE = 0.4
ENGLISH_SHARE = 0.25
COMMON_SHARE = 0.3
# The share of words that are Vietnamese syllables from which a text without marks that has a common word is
# Vietnamese.
PLAIN_VIETNAMESE_SHARE = 0.8


def language_of(text):
    """Vietnamese, English, or None when the text is too short or too mixed to tell.

    Example: language_of("lam di: nhan viec xet duyet S00055 va S00056") is "vi"."""
    words = WORD.findall(CODE.sub(" ", (text or "").lower()))
    if not words:
        return None
    marked = sum(1 for word in words if MARKED.search(word)) / len(words)
    if marked >= VIETNAMESE_SHARE:
        return VIETNAMESE
    common = sum(1 for word in words if fold(word) in COMMON)
    if common >= 2 and common / len(words) >= COMMON_SHARE:
        return VIETNAMESE
    if marked < ENGLISH_SHARE and len(words) >= 3:
        syllables = sum(1 for word in words if SYLLABLE.match(fold(word)))
        plain = common and syllables / len(words) >= PLAIN_VIETNAMESE_SHARE
        return VIETNAMESE if plain else ENGLISH
    return None


def latest_language(texts):
    """The language of the newest of `texts`, oldest first, that tells one, or None."""
    return next((found for found in map(language_of, reversed(list(texts))) if found), None)


def spoken_in(env, language):
    """The environment in the interface language of `language`, for the sentences the system writes the person; as it
    is when there is none or it is not installed."""
    lang = INTERFACE_LANGUAGES.get(language)
    if not lang or lang == env.lang or lang not in dict(env["res.lang"].get_installed()):
        return env
    return env(context={**env.context, "lang": lang})
