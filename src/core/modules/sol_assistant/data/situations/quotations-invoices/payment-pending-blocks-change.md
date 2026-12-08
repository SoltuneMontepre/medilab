# A pending payment blocks sending a revision, declining or cancelling
Keywords: pending payment, payment awaiting the accountant, cannot send revision, cannot decline quotation, cannot cancel order, pending amount, Payment confirmation task, khoản thu chờ xác nhận, khoan thu cho xac nhan, thanh toán, thanh toan, kế toán, ke toan

## When this applies
A payment of the order awaits the accountant: a cash or bank-transfer payment Sales recorded, or a bank transfer the customer reported on the portal.

## What MediLab does by itself
Sending a revision, declining the quotation and cancelling the order are refused with a message. The order shows the pending amount; it counts toward nothing and leaves the payment status unchanged. A Payment confirmation task waits in the accountants' queue. The customer sees that the payment is being verified, and the portal takes no second transfer report for the request until the accountant decides.

## Ways out
1. **Draft the revision meanwhile.** Who: Sales. Consequence: the draft can be sent once the accountant confirms or rejects the payment. Needs first: nothing.
2. **Confirm the payment.** Who: accountant. Consequence: the payment counts, its invoice is posted, a receipt is issued, and the rules for verified money apply. Needs first: nothing.
3. **Reject the payment.** The accountant gives a reason. Who: accountant. Consequence: the request or invoice stays as it was, the salesperson is told the reason, and the blocked changes are allowed again. Needs first: nothing.

## Not allowed
- Sending a revision, declining the quotation or cancelling the order before the accountant decides.
- A payment above what the request still needs.

## Who decides
The accountant, or an administrator, through the Payment confirmation task in the accountants' queue.

Source: docs/specs/payment-requests.md §Pending payments block changes; docs/specs/payments.md §Design; docs/functional/ecommerce_module/features/sales.md §3. Payment collection; docs/functional/ecommerce_module/features/accountant.md §2. Payments (US-A06 to US-A13); docs/functional/ecommerce_module/features/customer.md §3. Quotation, acceptance and payment; docs/functional/business-flows.md §WF-01-A4
