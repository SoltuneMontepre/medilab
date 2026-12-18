# The customer has not paid the advance, the balance or an invoice
Keywords: unpaid, payment not received, overdue invoice, payment reminder, advance not paid, balance not paid, order cannot be confirmed, công nợ, cong no, tạm ứng, tam ung, số dư, so du, hóa đơn, hoa don

## When this applies
- The advance is not verified in full.
- The balance payment request is still open.
- A posted invoice, such as the final invoice of a customer on credit, is unpaid after its due date.

## What MediLab does by itself
An order whose advance is not verified in full cannot be confirmed; a partial advance does not accept the quotation, which expires at its deadline. Samples a customer brings wait at reception until the advance is verified. The balance holds back neither sample collection nor testing, but the issued report reaches the customer only once the order is paid in full. A posted invoice past its due date reminds the customer on their chosen channel at a fixed interval until paid, and shows among the accountant's overdue invoices. An expired payment request sends no reminder.

## Ways out
1. **Pay on the portal.** With PayOS, or by reporting a bank transfer. Who: customer. Consequence: PayOS confirms an online payment; a reported transfer waits for the accountant. Needs first: nothing.
2. **Record a cash or transfer payment.** Who: Sales. Consequence: it counts once the accountant confirms it; instalments are agreed with Sales, who records them. Needs first: nothing.
3. **Extend or revise an expired quotation.** Who: Sales. Consequence: the advance can be paid again. Needs first: nothing.

## Not allowed
- Confirming an order before its full advance is verified.
- A payment above what is still owed.

## Who decides
The accountant confirms cash and bank-transfer payments; PayOS confirms online ones.

Source: docs/functional/ecommerce_module/features/sales.md §2. Quotation (Balance due, Acceptance), §4. Confirmation; docs/functional/ecommerce_module/features/accountant.md §2. Payments (US-A06 to US-A13); docs/functional/ecommerce_module/features/customer.md §3. Quotation, acceptance and payment; docs/specs/payment-requests.md §Expiry; docs/functional/business-flows.md §SF-01-E2, §WF-01-A1
