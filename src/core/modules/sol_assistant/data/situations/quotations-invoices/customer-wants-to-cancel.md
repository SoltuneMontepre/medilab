# A customer wants to cancel an order
Keywords: cancel an order, cancellation request, Request cancellation, withdraw a cancellation request, cancel part of the order, refund after cancelling, yêu cầu hủy, yeu cau huy, đơn hàng, don hang, yêu cầu thay đổi, yeu cau thay doi

## When this applies
A customer wants to cancel an order, before or after Sales confirms it, as a whole or in part.

## What MediLab does by itself
Before confirmation the portal order shows **Cancel**; after it, **Request cancellation**. A request needs a reason; it reaches the owning salesperson as a task, and the reason is kept in the order's history. Testing continues while it is undecided. An order has one open request, which the customer can withdraw while undecided. The customer gets an e-mail when it is accepted or declined. Accepting cancels the whole order; MediLab does not cancel part of an order yet, and does not cancel an order once its samples are collected.

## Ways out
1. **Cancel before confirmation.** Who: the customer, or Sales (or the Head of Sales if the order already has a verified payment). Consequence: the order and its open Sales tasks are cancelled for good. Needs first: no payment awaiting the accountant.
2. **Accept the whole order.** Who: Sales, or only the Head of Sales if the order already has a verified payment. Consequence: the order and its laboratory work are cancelled. Needs first: the samples are not collected yet.
3. **Decline with a reply.** Who: Sales. Consequence: the order is unchanged, and the reply shows on the order page. Needs first: nothing.

## Not allowed
- Cancelling while a payment awaits the accountant.
- Cancelling an order with a verified payment by anyone other than the Head of Sales (from either the order or a cancellation request).
- Cancelling the whole order once testing is completed or results are released.
- A refund in the system: a paid advance is settled with the customer outside the system.

## Who decides
Sales decides alone before the samples are collected, except when the order already has a verified payment—then only the Head of Sales may cancel it. Once samples are collected, MediLab cannot cancel the order and takes no change request on it yet: Sales tells the customer and turns to the Head of Sales. A test that will not be done is cancelled, with its reason, by the head of its testing department or the Lab Head.

Source: docs/functional/ecommerce_module/features/customer.md §2. Placing an order (Cancel), §Request cancel (US-C12); docs/functional/ecommerce_module/features/sales.md §5. Cancellation; docs/functional/business-flows.md §SF-02; docs/specs/payment-requests.md §Pending payments block changes
