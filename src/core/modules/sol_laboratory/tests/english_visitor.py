from odoo.tests import HttpCase

from odoo.addons.sol_laboratory.constants.routes import FRONTEND_LANGUAGE_COOKIE

ENGLISH = "en_US"


class EnglishVisitor(HttpCase):
    """A visitor who chose English, the language the checks on public pages read; a visitor reads Vietnamese otherwise."""

    def setUp(self):
        super().setUp()
        self.opener.cookies.set(FRONTEND_LANGUAGE_COOKIE, ENGLISH)
