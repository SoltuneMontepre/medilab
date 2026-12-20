from odoo import http
from odoo.http import request

from odoo.addons.sol_laboratory.constants.models import MODEL_DOCUMENT_LOCK
from odoo.addons.sol_laboratory.services.request_env import request_env
from odoo.addons.web.controllers.session import Session


def _readonly_unless_signed_in(_controller, _rule, _args):
    """Signing out writes the release of the user's document locks; a session nobody is signed in to writes nothing."""
    return not request.session.uid


class MedilabSession(Session):
    """Signing out leaves every document the user was editing: the page ends before its forms release their locks."""

    @http.route(readonly=_readonly_unless_signed_in)
    def logout(self, *args, **kw):
        self._release_document_locks()
        return super().logout(*args, **kw)

    @http.route(readonly=_readonly_unless_signed_in)
    def destroy(self, *args, **kw):
        self._release_document_locks()
        return super().destroy(*args, **kw)

    def _release_document_locks(self):
        uid = request.session.uid
        if uid:
            # The sign-out route runs without a user, so the environment takes the session's.
            request_env()(user=uid)[MODEL_DOCUMENT_LOCK]._release_edits_of_user("left")
