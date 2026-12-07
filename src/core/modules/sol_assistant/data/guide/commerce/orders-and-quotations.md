# Orders and quotations

Customers order tests on the portal, with its public catalog and cart, or through Sales. Every test request comes from an order Sales confirmed.

- **Order** (đơn hàng): a customer's order for tests; a draft on the portal is the cart. Statuses: draft, submitted, claimed, confirmed, completed (when its report is issued); or cancelled.
- **Quotation** (báo giá), number such as `0001 26/BG-VTT`, numbered again each year: the priced offer Sales sends. Statuses: draft, sent, accepted; or declined with a reason, expired (payment deadline passed) or revised (replaced by a new version). Its approval, when above the Head of Sales's thresholds: needed, requested, approved, or declined with a reason.
- **Advance** (tạm ứng): the part of the total paid before testing starts, chosen when sending; paying it in full accepts the quotation. Only the Head of Sales sends a quotation without one, to a customer allowed to order on credit.

## Flow

1. A customer submits a cart on the portal, or Sales creates the order, also from an order template (đơn hàng mẫu). A salesperson claims it from the unclaimed queue.
2. Sales chooses each line's way of testing, gives any discount, and requests the Head of Sales's approval when above the thresholds; the Head of Sales signs it.
3. Sales sends the quotation with the advance payment request, the payment deadline and the pickup day, and may extend the deadline until the order is confirmed.
4. The customer pays the advance or declines with a reason. While a payment waits for the accountant, the quotation can be revised but not sent, declined or cancelled.
5. Sales confirms the order (xác nhận đơn) once the advance is verified, or at once without an advance, which creates and confirms its test request.
6. Issuing the report completes the order and gives Sales a task to start the delivery.

Only Sales changes an expected return date, with the customer's agreement. A change request (yêu cầu thay đổi) also changes a quotation or an order whose process is completed. Their task types are quotation, quotation follow-up, quotation revision and order confirmation.

## Roles

- **Sales** (nhân viên kinh doanh): adds customers, claims orders, prepares and sends quotations, confirms orders, follows up customers and starts report deliveries.
- **Head of Sales** (trưởng phòng kinh doanh): sets the approval thresholds, approves quotations above them and allows customers to order on credit.
- **Customer** (khách hàng): orders, pays, follows progress and downloads reports on the portal; never uses the assistant.

## Words people use

- **Đơn hàng** and **đơn đặt hàng** both mean an order. **Giỏ hàng**: the cart. **Báo giá**, **bảng báo giá** and **phiếu báo giá** all mean a quotation.
- **Công nợ**: what customers still owe on posted invoices; **mua chịu** or **trả sau**: ordering on credit. **Chiết khấu**: a discount. **Gia hạn**: extending a payment deadline.
- **Unclaimed** orders wait in the Sales queue, oldest first. The sales pipeline (phễu bán hàng) counts orders by stage: unclaimed, draft, sent and unpaid, accepted, confirmed.
