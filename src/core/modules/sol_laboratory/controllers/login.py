from typing import Any, cast
from urllib.parse import urlencode

from odoo import http
from odoo.http import request

from odoo.addons.sol_laboratory.constants.models import MODEL_PERSON, MODEL_RES_USERS
from odoo.addons.sol_laboratory.constants.routes import FRONTEND_LANGUAGE_COOKIE, FRONTEND_PAGE
from odoo.addons.sol_laboratory.services.request_env import request_env
from odoo.addons.web.controllers.home import Home

SIGNING_CODE_PAGE = "/web/login/signing"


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

    # Every web login ends here once the session is signed in, after Odoo's own two-factor step when the person has
    # one, so the signing code is asked after it.
    def _login_redirect(self, uid, redirect=None):
        url = super()._login_redirect(uid, redirect=redirect)
        if request.session.uid and request_env()(user=uid)[MODEL_PERSON]._current()._signing_code_at_login():
            return f"{SIGNING_CODE_PAGE}?{urlencode({'redirect': url})}"
        return url

    @http.route(SIGNING_CODE_PAGE, type="http", auth="user", methods=["GET", "POST"], **FRONTEND_PAGE)
    def web_login_signing(self, redirect=None, code=None, skip=None, **_kw):
        """The signing code asked after login, which opens the session's signing window; skipping it leaves the code
        to the first signature."""
        person = request_env()[MODEL_PERSON]._current()
        if skip or not person._signing_code_at_login():
            return request.redirect(redirect or "/odoo")
        if request.httprequest.method == "POST":
            refusal = person._signing_try_code(code)
            if not refusal:
                return request.redirect(redirect or "/odoo")
        else:
            refusal = person._signing_codes_refused()
        return request.render(
            "sol_laboratory.login_signing_code", {"redirect": redirect, "error": refusal and refusal.args[0]}
        )
