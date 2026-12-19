from typing import TYPE_CHECKING

from odoo import api, models
from odoo.http import request

from odoo.addons.sol_laboratory.constants.models import MODEL_IR_HTTP, MODEL_PERSON, MODEL_RES_LANG
from odoo.addons.sol_laboratory.services.request_env import request_env

if TYPE_CHECKING:
    from medilab_model_types import Model_ir_http as IrHttpBase
else:
    IrHttpBase = object

VIETNAMESE = "vi_VN"


# HTTP
class IrHttp(models.AbstractModel, IrHttpBase):
    _inherit = MODEL_IR_HTTP

    def session_info(self):
        info = super().session_info()
        info["is_laboratory_person"] = bool(self.env[MODEL_PERSON]._current())
        return info

    @api.model
    def _get_default_lang(self):
        # A visitor who is not signed in reads the frontend pages, such as the sign-in page, in Vietnamese, at their
        # addresses without a language.
        if self._is_visitor():
            return self.env[MODEL_RES_LANG]._get_data(code=VIETNAMESE)
        return super()._get_default_lang()

    @classmethod
    def _match(cls, path):
        # The browser's language does not choose a visitor's: the address or their choice may, or else the default.
        env = request_env()
        browser_lang = env.context.get("lang")
        visitor = env[MODEL_IR_HTTP]._is_visitor()
        if visitor:
            request.update_context(lang=VIETNAMESE)
        try:
            return super()._match(path)
        finally:
            if visitor and not getattr(request, "is_frontend", False):
                request.update_context(lang=browser_lang)

    @api.model
    def _is_visitor(self):
        """Whether the request comes from someone not signed in, while Vietnamese is installed."""
        return bool(
            request
            and request.session
            and not request.session.uid
            and VIETNAMESE in self.env[MODEL_RES_LANG]._get_active_by("code")
        )
