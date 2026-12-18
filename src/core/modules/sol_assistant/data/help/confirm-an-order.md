# How do I confirm an order?
Keywords: confirm order, Order confirmation task, sale order, test request, feasibility, Warn, Refuse, Start sample collection, xác nhận đơn hàng, đơn hàng, yêu cầu thử nghiệm, đánh giá khả thi đơn hàng, bắt đầu lấy mẫu
Confirm an order once its quotation is accepted: its advance is verified in full, or the customer is allowed to order on credit and accepted it without an advance. An order whose advance is not verified in full cannot be confirmed. When the customer accepts, you get an Order confirmation task, due 24 elapsed hours later and done when you confirm. A confirmed order needs no approval.

**Feasibility.** Confirming checks the order's answers, **Can be performed** and **In time**, again. The administrator chooses what happens when an answer is not yes:
- **Warn** (the default): the order is confirmed and shows the reason it was confirmed despite.
- **Refuse**: the order is not confirmed. Revise the quotation, which works the expected return date out again and asks only for the advance still needed, and confirm once the customer agrees.

A subcontractor that became unavailable after the quotation was sent only warns. Two orders cannot both take the laboratory's last place.

**What confirming does.**
- Creates a test request, which the system confirms at once, with the expected samples and their tests, the committed return date and the request details you confirmed.
- Freezes the order: its customer, prices, validity date, parameters and methods change only through a revised quotation the customer accepts.
- For an order whose samples are still expected, gives you a Sample collection start task, due 24 elapsed hours later, to agree the collection with the customer.

**Next.** **Start sample collection** is available once the order is confirmed and free of any collection payment hold. Enter the appointment, its duration and place; an appointment in the past, or one from which the turnaround cannot meet the expected return date, is refused.

Source: docs/functional/ecommerce_module/features/sales.md, docs/functional/ecommerce_module/features/admin.md
