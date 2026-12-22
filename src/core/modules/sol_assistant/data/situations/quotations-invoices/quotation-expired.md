# The quotation passed its payment deadline
Keywords: quotation expired, payment deadline passed, extend the quotation, extend the deadline, late payment, advance not paid in time, báo giá, bao gia, tạm ứng, tam ung, yêu cầu thanh toán, yeu cau thanh toan

## When this applies
The payment deadline of the advance passes before verified payments reach the advance.

## What MediLab does by itself
The quotation is flagged expired, not cancelled. Its request stops taking new payments and its open PayOS links are cancelled. The quotation follow-up task stays open and becomes overdue. Payments already received stay on the order, and nothing is refunded. An expired request sends no reminder. The full advance received before the deadline and verified after it still accepts an unchanged quotation; money received after the deadline is recorded and reviewed.

## Ways out
1. **Extend the quotation.** Sales sets a later payment deadline. Who: Sales. Consequence: the request takes payments again, the follow-up task takes the new due date, and money received after the old deadline then counts. Needs first: nothing.
2. **Send a revision.** Who: Sales. Consequence: the follow-up task is done and the old request is superseded; the new one asks only for the advance still needed, with a default deadline counted from the day it is sent. Needs first: no payment of the order awaiting the accountant.
3. **Cancel the order.** When a partial advance was paid, Sales agrees with the customer to extend, revise or cancel. Who: Sales, or the customer. Consequence: money received stays on the order and is settled outside the system. Needs first: no payment of the order awaiting the accountant.

## Not allowed
- Taking new payments on an expired request.
- Cancelling the order or refunding for expiry alone.

## Who decides
Sales, with the customer.

Source: docs/functional/ecommerce_module/features/sales.md §2. Quotation (Payment deadline), §1. Orders and customers (Quotation follow-up task); docs/specs/payment-requests.md §Expiry, §Revisions; docs/business/payment-and-quotation.md; docs/functional/business-flows.md §WF-01-E2, §SF-01-E2
