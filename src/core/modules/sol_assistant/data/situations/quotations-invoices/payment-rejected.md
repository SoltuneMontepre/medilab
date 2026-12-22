# The accountant rejected a recorded payment
Keywords: payment rejected, reject a payment, rejection reason, recorded payment rejected, transfer not received, cash not confirmed, khoản thu chờ xác nhận, khoan thu cho xac nhan, thanh toán, thanh toan, kế toán, ke toan

## When this applies
The accountant rejects a pending payment, either a cash or bank-transfer payment Sales recorded or a bank transfer the customer reported on the portal, from a dialog that asks for the reason.

## What MediLab does by itself
The payment is cancelled and shows the reason. The payment request or invoice stays as it was, and the payment leaves the order's pending amount. The customer is sent a notice of the rejection. The Payment confirmation task is done, and, unless nothing is left to collect, the order's salesperson gets a Payment follow-up task with the reason, due 24 hours later, or it waits in the Sales queue when the order has no salesperson; the next payment recorded for the order marks it done. Sending a revision, declining the quotation and cancelling the order are allowed again, and the portal takes a new transfer report.

## Ways out
1. **Record the payment again.** Who: Sales. Consequence: a new pending payment waits for the accountant. Needs first: nothing.
2. **Report the transfer again.** Who: customer, on the portal. Consequence: a new pending payment waits for the accountant. Needs first: nothing.
3. **Make the change that waited.** Sending a revision, declining the quotation or cancelling the order. Who: Sales, or the customer for declining. Consequence: the change goes ahead. Needs first: no other payment of the order awaiting the accountant.

## Not allowed
- Rejecting without a reason.
- Counting a rejected payment toward the request or invoice.

## Who decides
The accountant, or an administrator.

Source: docs/functional/ecommerce_module/features/accountant.md §2. Payments (US-A06 to US-A13); docs/specs/payments.md §Design; docs/specs/payment-requests.md §Payments and their invoices, §Pending payments block changes; docs/functional/business-flows.md §SF-01-E1
