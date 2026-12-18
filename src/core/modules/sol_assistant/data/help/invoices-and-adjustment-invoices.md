# What invoices does an order get, and how is a posted invoice corrected?
Keywords: invoice, advance invoice, final invoice, adjustment invoice, Create invoices, Create Invoice, posting task, VietQR, overdue invoice, hóa đơn, hóa đơn điều chỉnh, hóa đơn tạm ứng, hóa đơn cuối, tạm ứng, số dư, thuế, công nợ
A payment request is never an invoice. Invoices are posted when money is collected.

- **Advance invoice**: posted by the system when a payment against the advance payment request is verified, for the amount received.
- **Final invoice**: posted by the system when a payment against the balance request is verified. The balance invoices together total the order total minus the advance invoices, and the closing invoice deducts all advance invoices and earlier balance instalments.
- **Final invoice of a customer on credit**: drafted once testing is completed by the accountant, or by a salesperson who holds the **Create invoices** permission (with **Create Invoice** on the confirmed order). A draft made by someone who cannot post it puts a posting task in the accountants' queue, due 24 elapsed hours later; the accountant posts it.

**Tax.** Catalog prices exclude VAT. Each line takes the tax of the quotation, at the rate in force on the quotation date, and the invoice shows net, tax and total separately.

**Sending.** Invoices are e-mailed with the PDF attached and can be downloaded as PDF. Each shows a VietQR code for the laboratory's bank account with the amount and invoice number. Customers see posted invoices on the portal.

**Correcting a posted invoice.** A posted invoice cannot be edited. The accountant creates an adjustment invoice (hóa đơn điều chỉnh) from it, holding only the difference as positive or negative lines, in the invoice's currency. It is posted, e-mailed and shown on the portal like any invoice, and the amount owed on the corrected invoice includes it. For example, an adjustment of −500,000 VND on a 5,000,000 VND invoice leaves 4,500,000 VND owed.

**Overdue.** A posted invoice past its due date unpaid is reminded to the customer at a fixed interval; the accountant sees the overdue list.

Source: docs/functional/ecommerce_module/features/accountant.md
