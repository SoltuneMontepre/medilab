# How are cash and bank-transfer payments recorded and confirmed?
Keywords: record payment, pending payment, confirm payment, reject payment, Payment confirmation task, bank transfer, cash, payment status, receipt, thanh toán, khoản thu chờ xác nhận, xác nhận thanh toán, từ chối thanh toán, chuyển khoản, tiền mặt, phiếu thu, kế toán
**Online payments** are verified by PayOS and need no confirmation; the order's salesperson is told on the order.

**Sales records a payment** the customer made to them in cash or by bank transfer: the amount, date and method, on the order. The record is **pending** and does not count as paid until the accountant confirms it. The order shows the pending amount so the same payment is not recorded twice, and the amount cannot exceed what the payment request still needs.

**The accountant confirms or rejects it.** Each pending payment, and each bank transfer a customer reports on the portal, puts a Payment confirmation task in the accountants' queue.
- Confirming counts the payment. The order's salesperson is told who confirmed it and the amount, and the system posts the invoice for the money received.
- Rejecting asks for a reason in a dialog. The payment shows the reason, the payment request or invoice stays as it was, and the salesperson is notified with the reason.

**The accountant sees the reference** of a pending payment as Reference, beside the payment method and in the Payments list: for a bank transfer, the reference sales entered; for cash, the quotation code.

**The accountant records a payment directly** by selecting the payment request, or the final invoice of a customer on credit, the amount, date and method. Choosing the request or invoice fills in the customer and the amount still owed; the method picks the cash or bank journal. Such a payment is confirmed at once.

**Rules.** A payment is money received against one payment request or the final invoice of a customer on credit. It can be less than the amount due (partially paid) but never more than the remaining amount. A receipt is issued for each confirmed payment. Every order shows not paid, partially paid or paid from its confirmed payments.

**While a payment is pending**, a revision cannot be sent, the quotation cannot be declined and the order cannot be cancelled.

Source: docs/functional/ecommerce_module/features/accountant.md, docs/functional/ecommerce_module/features/sales.md
