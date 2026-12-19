from typing import Any, cast

from odoo import http
from odoo.http import request

from odoo.addons.sol_laboratory.constants.models import MODEL_RES_USERS
from odoo.addons.sol_laboratory.constants.routes import FRONTEND_PAGE
from odoo.addons.sol_laboratory.services.request_env import request_env
from odoo.addons.web.controllers.home import Home

LANGUAGE_COOKIE = "frontend_lang"


class MedilabLogin(Home):
    # The sign-in page is a frontend page, as the sign-up page is: it reads in the language of its address or of the
    # visitor's choice. A frontend page is public, so the page itself decides who is signed in.
    @http.route(auth="public", **FRONTEND_PAGE)
    def web_login(self, *args, **kw):
        response = super().web_login(*args, **kw)
        if (request.params or {}).get("login_success") and request.session.uid:
            # The person then reads the frontend pages in their own language, not in the sign-in page's.
            lang = request_env()[MODEL_RES_USERS].sudo().browse(request.session.uid).lang
            if lang:
                # Odoo copies werkzeug's signature onto FutureResponse.set_cookie, which the type checker reads as unbound.
                cast("Any", request.future_response).set_cookie(LANGUAGE_COOKIE, lang)
        return response
