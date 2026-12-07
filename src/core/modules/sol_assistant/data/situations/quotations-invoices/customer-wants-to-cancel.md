# A customer wants to cancel an order
Keywords: cancel an order, cancellation request, Request cancellation, withdraw a cancellation request, cancel part of the order, refund after cancelling, yêu cầu hủy, yeu cau huy, đơn hàng, don hang, yêu cầu thay đổi, yeu cau thay doi

## When this applies
A customer wants to cancel an order, before or after Sales confirms it, as a whole or for its unfulfillable part.

## What MediLab does by itself
Before confirmation the portal order shows **Cancel**; after it, **Request cancellation**. A request needs a reason; it reaches the owning salesperson as a task, and the reason is kept in the order's history. Testing continues while it is undecided. An order has one open request, which the customer can withdraw while undecided. The customer gets an e-mail when it is accepted or declined.

## Ways out
1. **Cancel before confirmation.** Who: the customer, or Sales. Consequence: the order and its open Sales tasks are cancelled for good. Needs first: no payment awaiting the accountant.
2. **Accept the whole order.** Who: Sales. Consequence: the order and its laboratory work are cancelled. Needs first: no testing completed and no results released.
3. **Accept the unfulfillable part.** Who: Sales. Consequence: only that part is cancelled; other work and completed results are kept. Needs first: the affected sample tests may be cancelled under their rules.
4. **Decline with a reply.** Who: Sales. Consequence: the order is unchanged, and the reply shows on the order page. Needs first: nothing.

## Not allowed
- Cancelling while a payment awaits the accountant.
- Cancelling the whole order once testing is completed or results are released.
- A refund in the system: a paid advance is settled with the customer outside the system.

## Who decides
Sales decides alone before the samples are collected. After that, accepting goes through a change request the Head of Sales approves, and Sales tells the customer.

Source: docs/functional/ecommerce_module/features/customer.md §2. Placing an order (Cancel), §Request cancel (US-C12); docs/functional/ecommerce_module/features/sales.md §5. Cancellation; docs/functional/business-flows.md §SF-02; docs/specs/payment-requests.md §Pending payments block changes
