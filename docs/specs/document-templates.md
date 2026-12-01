# Document templates

Stories: US-AD36

## Goal

A laboratory lays out its own printed documents: its letterhead, its wording, its logo and the order of what is printed. A template is a DOCX file an administrator edits in ONLYOFFICE; MediLab fills its data bindings from business records and converts it to PDF. The mechanism is the one [Test reports](test-reports.md#templates) describes; this spec says how it carries more than one kind of document.

## Design

### Documents

A template (`medilab.report.template`) prints one document, its `document_type`, in one language: Vietnamese, English or bilingual. A template keeps its document and its language; another document or language needs another template.

| Document | Module | Printed from a template |
| --- | --- | --- |
| Test report | Laboratory | The report's DOCX draft and the PDF prepared for review, as [Test reports](test-reports.md) says |
| Handover record | Laboratory | The record's PDF: the one stored and emailed when the customer signs, and its print |
| Subcontract dispatch | Laboratory | The dispatch's print |
| Quotation | E-commerce | The quotation PDF: its preview, the PDF sent to the customer and the **Quotation / Order** print |
| Invoice | E-commerce | The PDF of a laboratory invoice (advance, final or adjustment): the one emailed to the customer, the portal download and its print |
| Payment receipt | E-commerce | The receipt of a customer's payment: the PDF sent when the payment is confirmed, and its print |
| Reconciliation day | E-commerce | The day's print |

- A module adds the documents it prints to the selection and gives each its bindings, the DOCX a new template starts from and the example values a preview prints. The stored document of a template stays the laboratory's field, so uninstalling the module leaves the templates of its documents, which then print nothing.
- One list, **Laboratory › Configuration › Document Templates**, holds the templates of every document, with their document and language.
- The permissions of templates and template versions cover every document; there is no permission per document.
- A new template of any document opens with the laboratory's letterhead as the test report's does: its logo beside its name, address, phone and tax number, over a rule, in Arial. A template made before keeps its letterhead.
- A document other than the test report leaves out what has nothing to print: the row of a table whose bindings all print nothing, the heading right before a block binding that prints nothing, and the paragraph whose bindings all print nothing when its other text is only their label, such as `Contact:`. A quotation of a customer without a contact person thus prints no contact row, and one of a laboratory without a bank account no payment details.
- Versions, previews, making a version available and archiving work the same for every document. A version becomes available only while its DOCX holds every required binding of its document, names no binding the document does not fill, and places each block binding as a paragraph of its own.

### Without ONLYOFFICE

On an installation without ONLYOFFICE no template applies: each document prints with its built-in layout, and the layout is not configurable.

The built-in layouts of the test report, the handover record, the subcontract dispatch, the reconciliation day and the audit report share one look: the laboratory's letterhead with its logo, a centered title over the document's number or period, labels beside their values, and ruled tables with a shaded header row and numbered rows. The quotation, the pro forma invoice, the invoice and the payment receipt keep the content Odoo prints, under the same letterhead and title in place of Odoo's document layout, so the document layout chosen in Odoo's settings no longer applies to them.

### Quotation

On an installation with ONLYOFFICE, a quotation prints from the latest available version of the first quotation template in the contact's language: Vietnamese for a contact whose language is Vietnamese, English for any other. Without an available template in that language it prints from a bilingual one, and without that from the built-in layout. A quotation prints one at a time from a template.

A sent quotation keeps the PDF it was sent with, so a later template version changes only the quotations sent after it.

A failed conversion refuses the print with a message; it never falls back to the built-in layout.

| Binding | Prints | Required |
| --- | --- | --- |
| `quotation_number` | The quotation's number, or the order's number before the quotation is sent | Yes |
| `quotation_date`, `validity_date` | The day of the quotation and the day it expires | No |
| `customer_name` | The customer's company | Yes |
| `customer_contact` | The contact the quotation goes to, when it is not the company itself | No |
| `customer_address`, `customer_tax_id` | The contact's address and the company's tax number | No |
| `salesperson` | The salesperson of the order | No |
| `lines` | A ruled table of the quoted lines with numbered rows: sample type, parameter or package, quantity, unit price, discount when a line has one, taxes and amount. A section or a note prints its text alone, and the down payments of a confirmed order are left out; a paragraph of its own | Yes |
| `amount_untaxed`, `amount_tax`, `amount_total` | The totals, with the currency | Only `amount_total` |
| `payment_details` | The laboratory's bank accounts, one per line; a paragraph of its own | No |

A new quotation template opens with the laboratory's letterhead, then the title over the quotation number, the customer and the dates in a table of labels and values, the quoted lines, the totals on right-aligned lines and the payment details. The laboratory removes any binding that is not required.

### Handover record

On an installation with ONLYOFFICE, a handover record prints from the latest available version of the first handover record template in the customer's language: Vietnamese for a customer whose language is Vietnamese, English for any other. Without an available template in that language it prints from a bilingual one, and without that from the built-in layout. Several records printed together use the built-in layout.

A signed record keeps the PDF it was signed with, so a later template version changes only the records signed after it.

A customer signs in the field, so a failed conversion does not refuse the signature: the record then prints with the built-in layout, and the failure is logged.

| Binding | Prints | Required |
| --- | --- | --- |
| `record_number` | The record's code | Yes |
| `request_code` | The test request's code | No |
| `handed_over_at` | When the samples were handed over, in the laboratory's time zone | No |
| `handed_over_by`, `received_by` | The customer's person who handed over and the staff member who received | No |
| `samples` | A ruled table with numbered rows: sample, expected and actual samples, amount, excess material, condition and note; a paragraph of its own | Yes |
| `signatures` | Both parties side by side: who handed over, with the picture of the customer's signature in the room to sign, and who received; a paragraph of its own | Yes |

The signature prints only as a PNG or JPEG picture in the body of the document, scaled into a room of 50 by 20 mm; in a header or a footer, or when it is no such picture, the room stays empty.

### Subcontract dispatch

On an installation with ONLYOFFICE, a subcontract dispatch prints from the latest available version of the first subcontract dispatch template in the language of who prints it: Vietnamese for a user whose language is Vietnamese, English for any other. Without an available template in that language it prints from a bilingual one, and without that from the built-in layout. Several dispatches printed together use the built-in layout.

A failed conversion refuses the print with a message; it never falls back to the built-in layout.

The template prints what the subcontractor needs to test the samples, and never the customer, the order or prices: no binding carries them.

| Binding | Prints | Required |
| --- | --- | --- |
| `dispatch_number` | The dispatch's code | Yes |
| `subcontractor` | The subcontractor | Yes |
| `contact_person` | The subcontractor's contact person | No |
| `sent_date`, `expected_date` | The day the samples were sent and the day the results are expected | No |
| `carrier` | The sample delivery staff who take the samples, then the delivery service and its tracking number | No |
| `tests` | A ruled table of the tests sent with numbered rows: lab code, sample type, parameter, method and due date; a paragraph of its own | Yes |

### Reconciliation day

On an installation with ONLYOFFICE, a reconciliation day prints from the latest available version of the first reconciliation day template in the language of who prints it: Vietnamese for a user whose language is Vietnamese, English for any other. Without an available template in that language it prints from a bilingual one, and without that from the built-in layout. Several days printed together use the built-in layout.

A failed conversion refuses the print with a message; it never falls back to the built-in layout.

| Binding | Prints | Required |
| --- | --- | --- |
| `day` | The day reconciled | Yes |
| `status` | Whether the day is open or locked | No |
| `transactions` | A ruled table of the day's PayOS transactions with numbered rows: bank reference, transfer, payment, invoices and a note for a missing payment, an overpayment or a payment recorded after the lock; a paragraph of its own | Yes |
| `transfer_total`, `payment_total`, `difference_total` | The totals of the transfers and of the payments and their difference, with the currency | Only `difference_total` |

### Payment receipt

On an installation with ONLYOFFICE, the receipt of a customer's payment prints from the latest available version of the first payment receipt template in the customer's language: Vietnamese for a customer whose language is Vietnamese, English for any other. Without an available template in that language it prints from a bilingual one, and without that from the built-in layout. Several receipts printed together, and the receipt of a payment to a vendor, use the built-in layout.

A receipt is sent as soon as a payment is confirmed, also by the payment gateway, so a failed conversion does not refuse it: the receipt then prints with the built-in layout, and the failure is logged.

| Binding | Prints | Required |
| --- | --- | --- |
| `receipt_number` | The payment's number | Yes |
| `payment_date` | The day of the payment | No |
| `customer_name` | The customer's company | Yes |
| `customer_address` | The customer's address | No |
| `payment_method` | The collection method: online, bank transfer or cash | No |
| `memo` | The payment's memo | No |
| `amount` | The amount paid, with the currency | Yes |
| `invoices` | A ruled table of the invoices the payment settles, with numbered rows: invoice date, invoice number, invoice amount and the amount still due; a paragraph of its own | No |

### Invoice

On an installation with ONLYOFFICE, a laboratory invoice, one with an invoice kind, prints from the latest available version of the first invoice template in the customer's language: Vietnamese for a customer whose language is Vietnamese, English for any other. Without an available template in that language it prints from a bilingual one, and without that from the built-in layout. Several invoices printed together, and a journal entry that is no laboratory invoice, use the built-in layout. Both of Odoo's invoice prints, with and without payments, use the template.

An invoice is posted and sent when a payment is verified, also by the payment gateway, so a failed conversion does not refuse it: the invoice then prints with the built-in layout, and the failure is logged.

A PDF printed from a template carries no embedded electronic invoice file, which the built-in layout embeds.

| Binding | Prints | Required |
| --- | --- | --- |
| `invoice_number` | The invoice's number | Yes |
| `invoice_kind` | Advance, final or adjustment | No |
| `invoice_date`, `due_date` | The day of the invoice and the day it is due | No |
| `order_number` | The order the invoice bills | No |
| `customer_name` | The party on the invoice that Sales confirmed in the [request details](../functional/ecommerce_module/features/sales.md#2-quotation-us-s05-to-us-s10-us-s21-us-s22-us-s27), or else the customer's company | Yes |
| `customer_address`, `customer_tax_id` | The address and tax ID of the party on the invoice, or else the customer's address and the company's tax number | No |
| `lines` | A ruled table of the invoiced lines with numbered rows: parameter or package, quantity, unit price, taxes and amount. A section or a note prints its text alone; a paragraph of its own | Yes |
| `amount_untaxed`, `amount_total` | The totals, with the currency | Only `amount_total` |
| `taxes` | The tax collected, one right-aligned line per tax; a paragraph of its own | No |
| `amount_paid`, `amount_owed` | What was paid on the invoice and, for an advance or a final invoice, what is still owed | No |
| `amount_in_words` | The total in words, in the customer's language | No |
| `payment_details` | The laboratory's bank accounts, one per line; a paragraph of its own | No |

## Acceptance criteria

- A laboratory invoice emailed or printed on an installation with an available invoice template is the template filled with the invoice.
- While ONLYOFFICE does not convert, the invoice is still posted and sent and its PDF has the built-in layout.

- The receipt of a confirmed customer payment on an installation with an available payment receipt template is the template filled with the payment and its invoices.
- While ONLYOFFICE does not convert, the payment is still confirmed and its receipt has the built-in layout.

- A reconciliation day printed on an installation with an available reconciliation day template is the template filled with the day's transactions and totals.

- A subcontract dispatch printed on an installation with an available subcontract dispatch template is the template filled with the dispatch, without the customer.

- A customer signs a handover record on an installation with an available handover record template; the stored and emailed PDF is the template filled with the record and the signature.
- While ONLYOFFICE does not convert, the customer still signs and the record's PDF has the built-in layout.

- An administrator creates a quotation template, edits it in ONLYOFFICE, previews it with example values and makes it available; the next quotation of a contact of that language prints from it.
- A quotation template whose DOCX misses a required binding, or holds a binding of the test report, cannot become available.
- A test report never uses a quotation template, and a quotation never a test report template.
- Without an available quotation template, or without ONLYOFFICE, the quotation prints with the built-in layout.
- A quotation sent before a new template version keeps its PDF.

## Related documents

- [Test reports](test-reports.md)
- [Laboratory files](laboratory-files.md)
- [Administrator](../functional/laboratory_module/features/admin.md)
- [Sales](../functional/ecommerce_module/features/sales.md)
