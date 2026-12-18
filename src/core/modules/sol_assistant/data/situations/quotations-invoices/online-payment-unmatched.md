# An online payment is not confirmed or matches no payment
Keywords: PayOS, online payment not confirmed, payment being confirmed, payment cancelled, missing payment, overpayment, late transfer, reconciliation, Check again, ngày đối soát, ngay doi soat, thanh toán, thanh toan

## When this applies
- After paying with PayOS, the return page shows the payment as cancelled or still being confirmed.
- A PayOS transaction has no payment in MediLab.
- A transfer arrives after the deadline, through a link of an earlier request, or for more than is owed.

## What MediLab does by itself
Only PayOS's signed notification confirms a payment; returning to the website does not. The return page reads its state again every 10 seconds and on **Check again**. A scheduled job asks PayOS about open links when notifications are missed; a payment reported after its link was cancelled or expired is still confirmed. A repeated notification records no second payment. A late transfer, or one to an earlier request, waits for the accountant. A transfer above what is owed is recorded in full and flagged. The reconciliation day flags transfers with no payment.

## Ways out
1. **Create the missing payments.** Who: accountant. Consequence: a transfer to the current request is posted at once; any other waits for confirmation. Needs first: nothing.
2. **Confirm or reject waiting payments.** Who: accountant. Consequence: the day stops waiting on them. Needs first: nothing.
3. **Accept the differences.** A rejected payment, an overpayment or a differing amount, with a reason. Who: accountant. Consequence: each transfer keeps who accepted it, when and why; an excess goes to the order's balance or is recorded for manual refund. Needs first: nothing.
4. **Lock the day.** Who: accountant. Consequence: its online payments can no longer be changed. Needs first: nothing missing, awaiting confirmation or not accepted.

## Not allowed
- Reopening a locked day.
- Refunding automatically or moving money to another order.

## Who decides
The accountant.

Source: docs/specs/payos.md §Design; docs/specs/payments.md §Design; docs/specs/payment-requests.md §Payments and their invoices; docs/functional/ecommerce_module/features/accountant.md §Reconciliation (US-A13); docs/functional/shared.md §2. PayOS (payments); docs/functional/business-flows.md §SF-01-E3
