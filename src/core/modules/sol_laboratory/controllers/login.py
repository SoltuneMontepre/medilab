from odoo import http

from odoo.addons.sol_laboratory.constants.routes import FRONTEND_PAGE
from odoo.addons.web.controllers.home import Home


class MedilabLogin(Home):
    # The sign-in page is a frontend page, as the sign-up page is: it reads in the language of its address or of the
    # visitor's choice. A frontend page is public, so the page itself decides who is signed in.
    @http.route(auth="public", **FRONTEND_PAGE)
    def web_login(self, *args, **kw):
        return super().web_login(*args, **kw)
