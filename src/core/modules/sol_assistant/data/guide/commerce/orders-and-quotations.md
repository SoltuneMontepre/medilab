# Orders and quotations

Customers order tests on the portal, with its public catalog and cart, or through Sales. Every test request comes from an order Sales confirmed.

- **Order** (đơn hàng): a customer's order for tests; a draft on the portal is the cart. Statuses: draft, submitted, claimed, confirmed, completed (when its report is issued); or cancelled.
- **Quotation** (báo giá), number such as `0001 26/BG-VTT`, numbered again each year: the priced offer Sales sends. Statuses: draft, sent, accepted; or declined with a reason, expired (payment deadline passed) or revised (replaced by a new version). Its approval, when above the Head of Sales's thresholds: needed, requested, approved, or declined with a reason.
- **Advance** (tạm ứng): the part of the total paid before testing starts, chosen when sending. A sent quotation waits for the customer to accept it: paying the advance in full accepts it, and a part of it does not. Only the Head of Sales sends a quotation without one, to a customer allowed to order on credit, who accepts it on the portal.
- **Payment and collection**, set before sending: the payment method (chuyển khoản, tiền mặt or online); the advance, in full, a percentage or a fixed amount; the rest due at sample collection (khi thu mẫu) or before the report (trước khi trả kết quả); and the samples picked up at the customer's address or brought in, on the expected pickup day (ngày lấy mẫu dự kiến) the expected return date counts from.
- **Dates**: the requested date (ngày khách yêu cầu), when the customer wants the results; the expected return date (ngày trả kết quả dự kiến), the date the order answers for; and each test's internal due date (hạn nội bộ), which the laboratory sets from it. A requested date earlier than the standard return date is a priority request (yêu cầu ưu tiên); accepting it adds the priority surcharge (phụ phí ưu tiên).

## Flow

1. A customer submits a cart on the portal, or Sales creates the order, also from an order template (đơn hàng mẫu). A salesperson claims it from the unclaimed queue.
2. Sales chooses each line's way of testing, gives any discount, and requests the Head of Sales's approval when above the thresholds; the Head of Sales signs it.
3. Sales sends the quotation with the advance payment request, the payment deadline and the pickup day, and may extend the deadline until the order is confirmed.
4. The customer accepts the quotation by paying the advance in full, or declines it with a reason. While a payment waits for the accountant, the quotation can be revised but not sent, declined or cancelled.
5. Sales confirms the order (xác nhận đơn) once the advance is verified, or at once without an advance, which creates and confirms its test request.
6. Issuing the report completes the order and gives Sales a task to start the delivery.

Only Sales changes an expected return date, with the customer's agreement. MediLab takes no change request on a quotation or an order yet. Their task types are quotation, quotation follow-up, quotation revision and order confirmation.

## Roles

- **Sales** (nhân viên kinh doanh): adds customers, claims orders, prepares and sends quotations, confirms orders, follows up customers and starts report deliveries.
- **Head of Sales** (trưởng phòng kinh doanh): sets the approval thresholds, approves quotations above them and allows customers to order on credit.
- **Customer** (khách hàng): orders, pays, follows progress and downloads reports on the portal; never uses the assistant.

## Words people use

- **Đơn hàng** and **đơn đặt hàng** both mean an order. **Giỏ hàng**: the cart. **Báo giá**, **bảng báo giá** and **phiếu báo giá** all mean a quotation.
- **Công nợ**: what customers still owe on posted invoices; **mua chịu** or **trả sau**: ordering on credit. **Chiết khấu**: a discount. **Gia hạn**: extending a payment deadline.
- **Unclaimed** orders wait in the Sales queue, oldest first. The sales pipeline (phễu bán hàng) counts orders by stage: unclaimed, draft, sent and unpaid, accepted, confirmed.
