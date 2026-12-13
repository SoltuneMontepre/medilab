from contextlib import suppress
from datetime import date
from urllib.parse import quote

from odoo import http
from odoo.exceptions import UserError
from odoo.http import request

from odoo.addons.sol_commerce.constants.models import MODEL_PRODUCT_TEMPLATE, MODEL_SALE_ORDER
from odoo.addons.sol_commerce.constants.orders import SOURCE_PORTAL, STATUS_DRAFT
from odoo.addons.sol_commerce.constants.xml_ids import PUBLIC_PARTNER
from odoo.addons.sol_commerce.controllers.portal_error import pop_error, redirect_with_error
from odoo.addons.sol_laboratory.constants.models import MODEL_CUSTOMER, MODEL_TEST_PARAMETER
from odoo.addons.sol_laboratory.constants.routes import FRONTEND_PAGE
from odoo.addons.sol_laboratory.services.request_env import request_env

CART_SESSION = "medilab_cart_id"
CART_DETAILS_SESSION = "medilab_cart_details"
# Set once the customer submits a cart, so the next item starts a new cart instead of reopening another draft.
CART_FRESH_SESSION = "medilab_cart_fresh"
CART_PATH = "/cart"
CATALOG_PATH = "/catalog"
ORDERS_PATH = "/orders"
DETAILS_PATH = "/cart/details"


class Catalog(http.Controller):
    @http.route("/catalog", type="http", auth="public", **FRONTEND_PAGE)
    def catalog(self, sample_type=None, group=None, name=None, price_min=None, price_max=None, **kwargs):
        products = request_env()[MODEL_PRODUCT_TEMPLATE]
        sample_types = products.catalog_filters()["sample_types"]
        groups = products.catalog_filters()["groups"]
        sample = self._record(sample_types, sample_type)
        parameter_group = self._record(groups, group)
        partner = request_env().user.partner_id
        found = (
            products.sudo()
            .search(products._catalog_domain(sample, parameter_group, name, price_min, price_max), order="name")
            .filtered(lambda product: product._customer_can_order() and product._orderable_within(sample, partner))
        )
        return request.render(
            "sol_commerce.catalog_page",
            {
                "groups": self._groups(found.filtered("parameter_id")),
                "error": pop_error(),
                "packages": found.filtered("service_package_id"),
                "sample_types": sample_types,
                "parameter_groups": groups,
                "sample_type": sample_type or "",
                "group": group or "",
                "name": name or "",
                "price_min": price_min or "",
                "price_max": price_max or "",
                **self._cart_summary(),
            },
        )

    @http.route("/catalog/packages/<int:product_tmpl_id>", type="http", auth="public", **FRONTEND_PAGE)
    def package(self, product_tmpl_id, line=None, **kwargs):
        product = request_env()[MODEL_PRODUCT_TEMPLATE].sudo().browse(product_tmpl_id).exists()
        if not product.sale_ok or not product.service_package_id or not product._customer_can_order():
            return request.redirect(CATALOG_PATH)
        cart_line = self._cart_package_line(product, line)
        return request.render(
            "sol_commerce.catalog_package_page",
            {
                "product": product,
                "offer": product._catalog_offer(),
                "sample_types": product._orderable_sample_types(request_env().user.partner_id),
                "cart_line": cart_line,
                "chosen": cart_line._package_parameter_ids() if cart_line else None,
                "error": pop_error(),
                **self._cart_summary(),
            },
        )

    def _cart_summary(self):
        """What the Cart button says: how many items the cart holds and their total excluding VAT."""
        cart = self._cart()
        return {
            "cart_quantity": int(sum(cart._catalog_lines().mapped("product_uom_qty"))),
            "cart_total": cart.catalog_total,
            "cart_currency": cart.currency_id or request_env().company.currency_id,
        }

    def _cart_package_line(self, product, line_id):
        """The cart's line of the package the customer is changing; empty when they are adding it."""
        if not line_id or not str(line_id).isdigit():
            return request_env()["sale.order.line"]
        variant = product.product_variant_ids[:1]
        return (
            self._cart()
            ._catalog_lines()
            .filtered(lambda item: bool(item.id == int(line_id) and item.product_id == variant))[:1]
        )

    @http.route("/catalog/add", type="http", auth="public", methods=["POST"], **FRONTEND_PAGE)
    def add(self, product_tmpl_id, quantity="1", buy_now=None, sample_type_id=None, **kwargs):
        product = request_env()[MODEL_PRODUCT_TEMPLATE].sudo().browse(int(product_tmpl_id)).exists()
        sample_type = self._record(product._orderable_sample_types(request_env().user.partner_id), sample_type_id)
        chosen = request.httprequest.form.getlist("parameter_ids")
        parameters = (
            request_env()[MODEL_TEST_PARAMETER].sudo().browse([int(value) for value in chosen if value.isdigit()])
            if product.service_package_id and "parameters_chosen" in kwargs
            else None
        )
        cart_line = self._cart_package_line(product, kwargs.get("line_id")) if parameters is not None else None
        try:
            if cart_line:
                self._cart().change_catalog_package(cart_line, self._quantity(quantity), parameters)
                return request.redirect(CART_PATH)
            self._get_or_create_cart().add_catalog_product(
                product, self._quantity(quantity), parameters, sample_type, sample_type_required=True
            )
        except UserError as error:
            back = f"{CATALOG_PATH}/packages/{product.id}" if parameters is not None else CATALOG_PATH
            return redirect_with_error(f"{back}?line={cart_line.id}" if cart_line else back, error)
        if parameters is not None and not buy_now:
            return request.redirect(f"{CATALOG_PATH}/packages/{product.id}?added=1")
        return request.redirect(CART_PATH)

    @http.route(CART_PATH, type="http", auth="public", **FRONTEND_PAGE)
    def cart(self, **kwargs):
        order = self._cart()
        return request.render(
            "sol_commerce.cart_page",
            {
                "order": order,
                "lines": order._catalog_lines(),
                "error": pop_error(),
            },
        )

    @http.route("/cart/line", type="http", auth="public", methods=["POST"], **FRONTEND_PAGE)
    def update_line(self, line_id, quantity="1", **kwargs):
        order = self._cart()
        line = order._catalog_lines().filtered(lambda item: bool(item.id == int(line_id)))[:1]
        if not line:
            return request.redirect(CART_PATH)
        try:
            qty = self._quantity(quantity, allow_zero=True)
        except UserError as error:
            return redirect_with_error(CART_PATH, error)
        if qty == 0:
            line.sudo().unlink()
        else:
            line.sudo().product_uom_qty = qty
            line._lock_catalog_price()
        return request.redirect(CART_PATH)

    @http.route("/cart/save", type="http", auth="public", methods=["POST"], **FRONTEND_PAGE)
    def save(self, requested_date=None, **kwargs):
        order = self._cart()
        if not order:
            return request.redirect("/catalog")
        try:
            order._set_portal_dates(requested_date)
        except UserError as error:
            return redirect_with_error(self._cart_back(requested_date), error)
        return request.redirect(f"{ORDERS_PATH}?saved=1")

    @http.route("/cart/check", type="http", auth="public", methods=["POST"], **FRONTEND_PAGE)
    def check(self, requested_date=None, **kwargs):
        """Keep the date the customer wants the results, then ask for the order's details."""
        order = self._cart()
        if not order:
            return request.redirect(CATALOG_PATH)
        try:
            order._set_portal_dates(requested_date)
            order._check_customer_items()
        except UserError as error:
            return redirect_with_error(self._cart_back(requested_date), error)
        return request.redirect(DETAILS_PATH)

    @http.route(DETAILS_PATH, type="http", auth="public", methods=["GET"], **FRONTEND_PAGE)
    def details(self, **kwargs):
        """The order's contact and sample collection, filled with what the customer chose before, beside the order."""
        order = self._cart()
        if not order._catalog_lines():
            return request.redirect(CART_PATH)
        order._prefill_collection()
        dated = order.sudo()
        contacts = order._contact_choices()
        stored = request.session.get(CART_DETAILS_SESSION) or {}
        latest_pickup = dated._latest_pickup_day()
        return request.render(
            "sol_commerce.cart_details_page",
            {
                "order": dated,
                "lines": dated._catalog_lines(),
                "error": pop_error(),
                "public": request_env().user._is_public(),
                "visitor": stored.get("visitor", {}) if stored.get("order_id") == order.id else {},
                "contacts": contacts,
                "chosen_contact": (dated.partner_id & contacts) or dated.partner_id,
                "collection_days": [
                    day
                    for day in dated._collection_days()
                    if not isinstance(latest_pickup, date) or day <= latest_pickup
                ],
                "latest_pickup": latest_pickup,
            },
        )

    @http.route(f"{DETAILS_PATH}/save", type="http", auth="public", methods=["POST"], **FRONTEND_PAGE)
    def save_details(self, **values):
        """Keep the details as the customer gives them, so they stay when the customer leaves and comes back."""
        order = self._cart()
        if not order:
            return request.make_response("", status=404)
        self._keep_details(order, values)
        return request.make_response("", status=204)

    @http.route("/cart/submit", type="http", auth="public", methods=["POST"], **FRONTEND_PAGE)
    def submit(self, **values):
        order = self._cart()
        if not order._catalog_lines():
            return request.redirect(CART_PATH)
        visitor = self._keep_details(order, values)
        try:
            order._check_portal_collection()
            order.action_submit(visitor)
        except UserError as error:
            return redirect_with_error(DETAILS_PATH, error)
        request.session.pop(CART_SESSION, None)
        request.session.pop(CART_DETAILS_SESSION, None)
        request.session[CART_FRESH_SESSION] = True
        return request.render("sol_commerce.order_submitted", {"order": order.sudo()})

    def _keep_details(self, order, values):
        """Keep the contact and the collection on the order, and a visitor's own details in the session."""
        contact_id = values.get("contact_id")
        if contact_id and contact_id.isdigit():
            with suppress(UserError):
                order.set_portal_contact(int(contact_id))
        order._save_portal_collection(values)
        visitor = {key: (values.get(key) or "").strip() for key in ("name", "email", "phone")}
        if request_env().user._is_public():
            stored = request.session.get(CART_DETAILS_SESSION) or {}
            kept = stored.get("visitor", {}) if stored.get("order_id") == order.id else {}
            visitor = {key: value or kept.get(key, "") for key, value in visitor.items()}
            request.session[CART_DETAILS_SESSION] = {"order_id": order.id, "visitor": visitor}
        return visitor

    def _groups(self, products):
        grouped = []
        for product in products.sorted(lambda item: (item.parameter_id.main_group_id.name or "", item.name or "")):
            group = product.parameter_id.main_group_id
            if grouped and grouped[-1][0] == group:
                grouped[-1][1] |= product
            else:
                grouped.append([group, product])
        return grouped

    def _cart(self):
        order = request_env()[MODEL_SALE_ORDER].sudo().browse(request.session.get(CART_SESSION) or []).exists()
        user = request_env().user
        if order and order.order_status == STATUS_DRAFT and order.source == SOURCE_PORTAL:
            if user._is_public() or order._owned_by(user):
                return order
        if not user._is_public() and not request.session.get(CART_FRESH_SESSION):
            commercial = user.partner_id.commercial_partner_id
            existing = (
                request_env()[MODEL_SALE_ORDER]
                .sudo()
                .search(
                    [
                        ("order_status", "=", STATUS_DRAFT),
                        ("source", "=", SOURCE_PORTAL),
                        "|",
                        ("customer_id", "child_of", commercial.id),
                        ("partner_id", "child_of", commercial.id),
                    ],
                    limit=1,
                    order="id desc",
                )
            )
            if existing:
                request.session[CART_SESSION] = existing.id
                return existing
        return request_env()[MODEL_SALE_ORDER].sudo()

    def _get_or_create_cart(self):
        order = self._cart()
        if order:
            return order
        user = request_env().user
        if user._is_public():
            partner = request_env().ref(PUBLIC_PARTNER)
            customer_id = False
        else:
            customer_id = user.partner_id.commercial_partner_id.id
            # A business's order starts with its default contact, which the customer can change in the cart.
            partner = request_env()[MODEL_CUSTOMER]._of_user(user).default_contact_id or user.partner_id
        order = (
            request_env()[MODEL_SALE_ORDER]
            .sudo()
            .create(
                {
                    "partner_id": partner.id,
                    "customer_id": customer_id,
                    "source": SOURCE_PORTAL,
                    "order_status": STATUS_DRAFT,
                    "user_id": False,
                }
            )
        )
        request.session[CART_SESSION] = order.id
        return order

    def _record(self, records, value):
        if not value:
            return records.browse()
        try:
            record_id = int(value)
        except ValueError:
            return records.browse()
        return records.browse(record_id).exists()

    def _cart_back(self, requested_date):
        # Back to the cart, keeping the date the customer entered.
        return f"{CART_PATH}?requested_date={quote(requested_date or '')}"

    def _id(self, value):
        # A posted record id, or None when the field was not posted or is not a number.
        return int(value) if value and value.isdigit() else None

    def _quantity(self, value, allow_zero=False):
        try:
            quantity = float(value)
        except (TypeError, ValueError) as error:
            raise UserError(request_env()._("A catalog line needs a quantity of at least 1.")) from error
        if quantity == 0 and allow_zero:
            return 0
        if quantity < 1:
            raise UserError(request_env()._("A catalog line needs a quantity of at least 1."))
        if not quantity.is_integer():
            raise UserError(request_env()._("A catalog line needs a whole number of tests."))
        return quantity
