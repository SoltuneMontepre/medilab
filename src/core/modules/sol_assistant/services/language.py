"""The language a text is written in, Vietnamese or English, told simply: by the share of its words with Vietnamese
letters or tone marks, or, for Vietnamese typed without them, by its common words."""

import re

from odoo.addons.sol_assistant.services.lookup import fold

VIETNAMESE = "vi"
ENGLISH = "en"
LANGUAGE_NAMES = {VIETNAMESE: "Vietnamese", ENGLISH: "English"}

MARKED = re.compile(r"[ăâđêôơưàáảãạằắẳẵặầấẩẫậèéẻẽẹềếểễệìíỉĩịòóỏõọồốổỗộờớởỡợùúủũụừứửữựỳýỷỹỵ]")
WORD = re.compile(r"[^\W\d_]+")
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


def language_of(text):
    """Vietnamese, English, or None when the text is too short or too mixed to tell."""
    words = WORD.findall((text or "").lower())
    if not words:
        return None
    marked = sum(1 for word in words if MARKED.search(word)) / len(words)
    if marked >= VIETNAMESE_SHARE:
        return VIETNAMESE
    common = sum(1 for word in words if fold(word) in COMMON)
    if common >= 2 and common / len(words) >= COMMON_SHARE:
        return VIETNAMESE
    if marked < ENGLISH_SHARE and len(words) >= 3:
        return ENGLISH
    return None
