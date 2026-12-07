from urllib.parse import urlencode

from odoo import http
from odoo.http import request

from odoo.addons.sol_laboratory.constants.models import MODEL_PERSON
from odoo.addons.sol_laboratory.constants.routes import FRONTEND_PAGE
from odoo.addons.sol_laboratory.services.request_env import request_env
from odoo.addons.web.controllers.home import Home

SIGNING_CODE_PAGE = "/web/login/signing"


class MedilabLogin(Home):
    # The sign-in page is a frontend page, as the sign-up page is: it reads in the language of its address or of the
    # visitor's choice. A frontend page is public, so the page itself decides who is signed in.
    @http.route(auth="public", **FRONTEND_PAGE)
    def web_login(self, *args, **kw):
        return super().web_login(*args, **kw)

    # Every web login ends here once the session is signed in, after Odoo's own two-factor step when the person has
    # one, so the signing code is asked after it.
    def _login_redirect(self, uid, redirect=None):
        url = super()._login_redirect(uid, redirect=redirect)
        if request.session.uid and request_env()(user=uid)[MODEL_PERSON]._current()._signing_code_at_login():
            return f"{SIGNING_CODE_PAGE}?{urlencode({'redirect': url})}"
        return url

    @http.route(SIGNING_CODE_PAGE, type="http", auth="user", methods=["GET", "POST"], sitemap=False, **FRONTEND_PAGE)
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
