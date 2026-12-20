from odoo import http
from odoo.exceptions import UserError
from odoo.http import request

from odoo.addons.portal.controllers.portal import CustomerPortal
from odoo.addons.sol_laboratory.constants.models import MODEL_SUBCONTRACT_DISPATCH
from odoo.addons.sol_laboratory.constants.portal import (
    DISPATCH_COUNTER,
    DISPATCHES_PAGE,
    PORTAL_VIEW_DUE,
    PORTAL_VIEW_OVERDUE,
)
from odoo.addons.sol_laboratory.constants.routes import FRONTEND_PAGE
from odoo.addons.sol_laboratory.models.sample_collection.subcontract_dispatch import SENT_STATUSES
from odoo.addons.sol_laboratory.services.request_env import request_env

# The session key holding why the last result entered on a dispatch page was refused.
ERROR_KEY = "sol_laboratory_dispatch_error"


class MedilabDispatchPortal(CustomerPortal):
    """Subcontractors' people see the dispatches sent to their subcontractor and enter the results."""

    def _prepare_portal_counter_values(self, counter):
        if counter == DISPATCH_COUNTER:
            domain = request_env()[MODEL_SUBCONTRACT_DISPATCH]._portal_domain(request_env().user)
            return MODEL_SUBCONTRACT_DISPATCH, domain, "sudo"
        return super()._prepare_portal_counter_values(counter)

    @http.route(DISPATCHES_PAGE, type="http", auth="user", **FRONTEND_PAGE)
    def portal_my_dispatches(self, status=None, **kwargs):
        dispatches = request_env()[MODEL_SUBCONTRACT_DISPATCH]
        labels = dict(dispatches._fields["status"]._description_selection(request_env()))
        views = {PORTAL_VIEW_DUE: request_env()._("Results due"), PORTAL_VIEW_OVERDUE: request_env()._("Overdue")}
        status = status if status in SENT_STATUSES or status in views else None
        values = self._prepare_portal_layout_values()
        values.update(
            page_name="dispatches",
            dispatches=dispatches._portal_listed(request_env().user, status),
            has_dispatches=bool(dispatches.sudo().search_count(dispatches._portal_domain(request_env().user), limit=1)),
            statuses=[(value, labels[value]) for value in SENT_STATUSES] + list(views.items()),
            status=status,
        )
        return request.render("sol_laboratory.portal_my_dispatches", values)

    @http.route(f"{DISPATCHES_PAGE}/<int:dispatch_id>", type="http", auth="user", **FRONTEND_PAGE)
    def portal_my_dispatch(self, dispatch_id, **kwargs):
        dispatch = self._dispatches(dispatch_id)
        if not dispatch:
            return request.redirect(DISPATCHES_PAGE)
        return self._render_dispatch(dispatch, error=request.session.pop(ERROR_KEY, None))

    @http.route(
        f"{DISPATCHES_PAGE}/<int:dispatch_id>/receive", type="http", auth="user", methods=["POST"], **FRONTEND_PAGE
    )
    def portal_confirm_receipt(self, dispatch_id, **kwargs):
        dispatch = self._dispatches(dispatch_id)
        if not dispatch:
            return request.redirect(DISPATCHES_PAGE)
        try:
            dispatch._portal_confirm_receipt()
        except UserError as error:
            request.session[ERROR_KEY] = str(error)
        return request.redirect(f"{DISPATCHES_PAGE}/{dispatch_id}")

    @http.route(
        f"{DISPATCHES_PAGE}/<int:dispatch_id>/results", type="http", auth="user", methods=["POST"], **FRONTEND_PAGE
    )
    def portal_enter_result(
        self, dispatch_id, sample_test_id="", value=None, value_text=None, result_kind=None, **kwargs
    ):
        dispatch = self._dispatches(dispatch_id)
        if not dispatch:
            return request.redirect(DISPATCHES_PAGE)
        try:
            # A check after the result is written refuses it too, so the savepoint takes the result back.
            with request_env().cr.savepoint():
                dispatch._portal_enter_result(
                    int(sample_test_id) if sample_test_id.isdigit() else 0, value, value_text, result_kind
                )
        except UserError as error:
            # Kept in the session, not the address: the page shows only the system's own message.
            request.session[ERROR_KEY] = str(error)
        return request.redirect(f"{DISPATCHES_PAGE}/{dispatch_id}")

    @http.route(
        f"{DISPATCHES_PAGE}/<int:dispatch_id>/files", type="http", auth="user", methods=["POST"], **FRONTEND_PAGE
    )
    def portal_upload_files(self, dispatch_id, sample_id="", **kwargs):
        dispatch = self._dispatches(dispatch_id)
        if not dispatch:
            return request.redirect(DISPATCHES_PAGE)
        try:
            # Each file is stored on its own, so a refused file leaves the ones before it uploaded.
            for upload in request.httprequest.files.getlist("files"):
                with request_env().cr.savepoint():
                    dispatch._portal_upload(
                        int(sample_id) if sample_id.isdigit() else 0, upload.filename, upload.read()
                    )
        except UserError as error:
            request.session[ERROR_KEY] = str(error)
        return request.redirect(f"{DISPATCHES_PAGE}/{dispatch_id}#files")

    @http.route(
        f"{DISPATCHES_PAGE}/<int:dispatch_id>/files/<int:version_id>", type="http", auth="user", **FRONTEND_PAGE
    )
    def portal_open_file(self, dispatch_id, version_id, **kwargs):
        dispatch = self._dispatches(dispatch_id)
        if not dispatch:
            return request.redirect(DISPATCHES_PAGE)
        try:
            address = dispatch._portal_file_address(version_id)
        except UserError as error:
            request.session[ERROR_KEY] = str(error)
            return request.redirect(f"{DISPATCHES_PAGE}/{dispatch_id}#files")
        return request.redirect(address, local=False)

    def _render_dispatch(self, dispatch, error=None):
        results = dispatch.sample_test_ids.result_ids.filtered(
            lambda result: result.is_reported and not result.is_replaced
        )
        values = self._prepare_portal_layout_values()
        values.update(
            page_name="dispatch",
            dispatch=dispatch,
            results={result.sample_test_id.id: result for result in results},
            files=dispatch._portal_files(),
            rejections={
                result.sample_test_id.id: result._approval_rejection_reason()
                for result in results.filtered(lambda result: result.status == "rejected")
            },
            error=error,
        )
        return request.render("sol_laboratory.portal_my_dispatch", values)

    def _dispatches(self, dispatch_id=None):
        return request_env()[MODEL_SUBCONTRACT_DISPATCH]._portal_dispatches(request_env().user, dispatch_id)
