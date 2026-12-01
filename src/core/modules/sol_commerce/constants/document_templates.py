"""The quotation, the invoice, the payment receipt and the reconciliation day as documents a template prints, and
their data bindings."""

# The document type of the templates that print quotations.
DOCUMENT_QUOTATION = "quotation"
# Bindings holding one line of text, by the key of their label.
QUOTATION_SCALAR_BINDINGS = {
    "quotation_number": "number",
    "quotation_date": "date",
    "validity_date": "validity",
    "customer_name": "customer",
    "customer_contact": "contact",
    "customer_address": "address",
    "customer_tax_id": "tax_id",
    "salesperson": "salesperson",
    "amount_untaxed": "untaxed",
    "amount_tax": "tax",
    "amount_total": "total",
}
# Bindings holding paragraphs and tables, by the key of their label.
QUOTATION_BLOCK_BINDINGS = {"lines": "lines", "payment_details": "payment"}
# The bindings an available template version must hold; a laboratory leaves out any of the others.
QUOTATION_REQUIRED_BINDINGS = ("quotation_number", "customer_name", "lines", "amount_total")
# The bindings a new template prints as lines under the quoted lines, right-aligned.
QUOTATION_TOTAL_BINDINGS = ("amount_untaxed", "amount_tax", "amount_total")
# The share of the page width each column of the quoted lines takes, and the columns printed centered or right-aligned.
QUOTATION_COLUMN_WEIGHTS = {
    "no": 8,
    "sample_type": 16,
    "item": 25,
    "quantity": 12,
    "unit_price": 13,
    "discount": 8,
    "taxes": 9,
    "amount": 14,
}
QUOTATION_CENTERED_COLUMNS = ("no", "quantity", "discount", "taxes")
QUOTATION_RIGHT_COLUMNS = ("unit_price", "amount")

# The document type of the templates that print reconciliation days.
DOCUMENT_RECONCILIATION_DAY = "reconciliation_day"
# The bindings of a reconciliation day holding one line of text, by the key of their label.
RECONCILIATION_SCALAR_BINDINGS = {
    "day": "day",
    "status": "status",
    "transfer_total": "transfer_total",
    "payment_total": "payment_total",
    "difference_total": "difference",
}
# The binding of a reconciliation day holding a table, by the key of its label.
RECONCILIATION_BLOCK_BINDINGS = {"transactions": "transactions"}
# The bindings an available reconciliation day template must hold; a laboratory leaves out any of the others.
RECONCILIATION_REQUIRED_BINDINGS = ("day", "transactions", "difference_total")
# The bindings a new template prints as lines under the transactions, right-aligned.
RECONCILIATION_TOTAL_BINDINGS = ("transfer_total", "payment_total", "difference_total")
# The share of the page width each column of the transactions takes, and the columns printed right-aligned.
RECONCILIATION_COLUMN_WEIGHTS = {"no": 7, "reference": 22, "transfer": 16, "payment": 16, "invoice": 19, "note": 20}
RECONCILIATION_RIGHT_COLUMNS = ("transfer", "payment")

# The document type of the templates that print payment receipts.
DOCUMENT_PAYMENT_RECEIPT = "payment_receipt"
# The bindings of a payment receipt holding one line of text, by the key of their label.
RECEIPT_SCALAR_BINDINGS = {
    "receipt_number": "number",
    "payment_date": "date",
    "customer_name": "customer",
    "customer_address": "address",
    "payment_method": "method",
    "memo": "memo",
    "amount": "amount",
}
# The binding of a payment receipt holding a table, by the key of its label.
RECEIPT_BLOCK_BINDINGS = {"invoices": "invoices"}
# The bindings an available payment receipt template must hold; a laboratory leaves out any of the others.
RECEIPT_REQUIRED_BINDINGS = ("receipt_number", "customer_name", "amount")
# The share of the page width each column of the paid invoices takes, and the columns printed right-aligned.
RECEIPT_COLUMN_WEIGHTS = {"no": 8, "invoice_date": 20, "invoice": 28, "invoice_amount": 22, "due": 22}
RECEIPT_RIGHT_COLUMNS = ("invoice_amount", "due")

# The document type of the templates that print invoices.
DOCUMENT_INVOICE = "invoice"
# The bindings of an invoice holding one line of text, by the key of their label.
INVOICE_SCALAR_BINDINGS = {
    "invoice_number": "number",
    "invoice_kind": "kind",
    "invoice_date": "date",
    "due_date": "due_date",
    "order_number": "order",
    "customer_name": "customer",
    "customer_address": "address",
    "customer_tax_id": "tax_id",
    "amount_untaxed": "untaxed",
    "amount_total": "total",
    "amount_paid": "paid",
    "amount_owed": "owed",
    "amount_in_words": "words",
}
# The bindings of an invoice holding paragraphs and tables, by the key of their label.
INVOICE_BLOCK_BINDINGS = {"lines": "lines", "taxes": "taxes", "payment_details": "payment"}
# The bindings an available invoice template must hold; a laboratory leaves out any of the others.
INVOICE_REQUIRED_BINDINGS = ("invoice_number", "customer_name", "lines", "amount_total")
# The bindings a new template prints beside their labels above the lines.
INVOICE_HEADER_BINDINGS = (
    "invoice_number",
    "invoice_kind",
    "invoice_date",
    "due_date",
    "order_number",
    "customer_name",
    "customer_address",
    "customer_tax_id",
)
# The share of the page width each column of the invoiced lines takes, and the columns printed centered or
# right-aligned.
INVOICE_COLUMN_WEIGHTS = {"no": 8, "item": 38, "quantity": 12, "unit_price": 15, "taxes": 10, "amount": 17}
INVOICE_CENTERED_COLUMNS = ("no", "quantity", "taxes")
INVOICE_RIGHT_COLUMNS = ("unit_price", "amount")
