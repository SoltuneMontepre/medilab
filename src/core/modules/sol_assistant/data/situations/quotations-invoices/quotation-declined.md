# The customer declined the quotation
Keywords: quotation declined, customer declined, decline reason, Quotation revision task, revise the quotation, send a new version, báo giá, bao gia, yêu cầu thanh toán, yeu cau thanh toan, tạm ứng, tam ung

## When this applies
The customer declined a sent quotation on the portal and gave a reason.

## What MediLab does by itself
The advance payment request becomes Superseded at once and its open PayOS links are cancelled. The quotation carries the customer's reason, Sales is notified, and the order's salesperson gets a Quotation revision task, due 24 elapsed hours later; the quotation follow-up task is done. The order stays open, and the customer sees it as Quoted. Money already verified stays on the order.

## Ways out
1. **Revise and send again.** **Revise quotation** copies the quotation into a new draft, and **Send quotation** sends it. Who: the order's salesperson. Consequence: the old version becomes read-only, the customer sees the revision list, the new request asks only for the advance still needed, and the Quotation revision task is done. Needs first: nothing.
2. **Cancel the order.** Who: the customer, or Sales before the samples are collected. Consequence: the order's open Sales tasks are cancelled; an advance already paid is not returned automatically and is settled outside the system. Needs first: no payment of the order awaiting the accountant.

## Not allowed
- Declining while a payment of the order awaits the accountant.
- Sending or confirming the old version of a revised quotation.

## Who decides
The order's salesperson revises. The customer accepts the revision by paying its advance; when the money already verified covers it, the customer must still agree to the new version.

Source: docs/functional/ecommerce_module/features/sales.md §1. Orders and customers (Answer tasks, Quotation follow-up task), §2. Quotation (Revisions, Acceptance), §5. Cancellation; docs/functional/ecommerce_module/features/customer.md §3. Quotation, acceptance and payment, §2. Placing an order (Cancel); docs/functional/business-flows.md §WF-01-E1; docs/specs/payment-requests.md §Revisions, §Acceptance and the start of work
