from typing import Any, cast

from odoo import http
from odoo.http import request

from odoo.addons.sol_laboratory.constants.models import MODEL_RES_USERS
from odoo.addons.sol_laboratory.constants.routes import FRONTEND_LANGUAGE_COOKIE, FRONTEND_PAGE
from odoo.addons.sol_laboratory.services.request_env import request_env
from odoo.addons.web.controllers.home import Home


class MedilabLogin(Home):
    # The sign-in page is a frontend page, as the sign-up page is: it reads in the language of its address or of the
    # visitor's choice. A frontend page is public, so the page itself decides who is signed in.
    @http.route(auth="public", **FRONTEND_PAGE)
    def web_login(self, *args, **kw):
        response = super().web_login(*args, **kw)
        if (request.params or {}).get("login_success"):
            self._follow_user_language()
        return response

    def _follow_user_language(self):
        """Once signed in, the frontend pages read in the person's own language, not in the one the sign-in page was
        read in: the browser's language cookie, which outranks the person's language, takes theirs."""
        lang = request_env()[MODEL_RES_USERS].sudo().browse(request.session.uid).lang
        if lang:
            # Odoo copies werkzeug's signature onto FutureResponse.set_cookie, which the type checker reads as unbound.
            cast("Any", request.future_response).set_cookie(FRONTEND_LANGUAGE_COOKIE, lang)
