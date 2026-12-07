"""Keywords of the guide's parts and of the help topics, found in what a person writes. A keyword is listed with its
Vietnamese marks and without them; a short one without its marks is often an English word, such as tổ and to or máy and
may, so a short keyword is found only with its marks."""

import re

from odoo.addons.sol_assistant.constants.guide import SHORT_KEYWORD
from odoo.addons.sol_assistant.services.lookup import fold


def forms(keywords):
    """One form of each keyword, lowercase: the one with marks when it is listed with them."""
    found = {}
    for keyword in keywords:
        keyword = keyword.lower().strip()
        plain = fold(keyword)
        if plain and (plain not in found or keyword != plain):
            found[plain] = keyword
    return list(found.values())


def whole(word, text):
    return re.search(rf"(?<!\w){re.escape(word)}(?!\w)", text) is not None


class Words:
    """What a person wrote, as written and without marks."""

    def __init__(self, text):
        self.text = (text or "").lower()
        self.folded = fold(self.text)

    def has(self, keyword):
        """Whether a keyword in one of its forms is a whole word or phrase of the text."""
        plain = fold(keyword)
        if plain == keyword:
            return whole(plain, self.folded)
        return whole(keyword, self.text) or (len(plain) > SHORT_KEYWORD and whole(plain, self.folded))

    def found(self, keywords):
        """The keywords found, in their forms."""
        return [keyword for keyword in forms(keywords) if self.has(keyword)]
