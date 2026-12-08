"""External ids of records the E-commerce module refers to from Python code."""

MODULE = "sol_commerce"
ALL_ORDERS_GROUP = "sol_commerce.group_all_orders"
CANCELLATION_TASK_TYPE = "sol_commerce.task_type_order_cancellation"
# The service product of the discount line given on a whole quotation.
DISCOUNT_PRODUCT = "sol_commerce.product_quotation_discount"
# The table of expected samples, containers and amounts that the order form, the portal and the quotation show.
EXPECTED_SAMPLING_TEMPLATE = "sol_commerce.expected_sampling"
# Odoo's group that shows the discount of order lines and the whole-order discount.
LINE_DISCOUNT_GROUP = "sale.group_discount_per_so_line"
MAIN_COMPANY = "base.main_company"
# The service product of the surcharge line an accepted priority order adds.
PRIORITY_SURCHARGE_PRODUCT = "sol_commerce.product_priority_surcharge"
PAYMENT_RECEIPT_REPORT = "account.action_report_payment_receipt"
# The sequence PayOS order codes are taken from.
PAYOS_ORDER_SEQUENCE = "sol_commerce.seq_payos_order"
PUBLIC_PARTNER = "base.public_partner"
QUOTATION_REPORT = "sale.action_report_saleorder"
RECONCILIATION_DAY_REPORT = "sol_commerce.action_report_reconciliation_day"
# The invoice report Odoo and the accountant print.
INVOICE_REPORT = "account.account_invoices"
# Odoo's two prints of an invoice: with the payments made on it and without.
INVOICE_REPORTS = (INVOICE_REPORT, "account.account_invoices_without_payment")
# Odoo's portal home cards of sales orders and quotations, which customers do not use.
SALE_PORTAL_ENTRIES = ("sale.portal_quotations_to_review", "sale.portal_your_orders")
SUPPORT_TASK_TYPE = "sol_commerce.task_type_support_request"
# The generated accesses that a salesperson's support request permissions give.
SUPPORT_READ_ACCESS = "sol_laboratory.access_permission_support_request_read_all"
SUPPORT_EDIT_ACCESS = "sol_laboratory.access_permission_support_request_edit_all"
VIETNAM = "base.vn"
VND = "base.VND"
# The lists the overviews count and open.
CASH_FLOW_REPORT_ACTION = "sol_commerce.action_medilab_cash_flow_report"
INVOICE_ACTION = "sol_commerce.action_medilab_invoice"
ORDER_ACTION = "sol_commerce.action_medilab_sale_order"
OUTSTANDING_REPORT_ACTION = "sol_commerce.action_medilab_outstanding_report"
PAYMENT_ACTION = "sol_commerce.action_medilab_payment"
RECONCILIATION_ACTION = "sol_commerce.action_medilab_reconciliation_day"
REVENUE_REPORT_ACTION = "sol_commerce.action_medilab_revenue_report"
