# Orders and quotations

E-commerce is the customer portal with its public catalog and cart, and the customers, orders, quotations, payment requests, invoices, payments, support and cancellation requests, and sales and finance analytics behind it. It works in Odoo's Sales and Accounting apps. With E-commerce, every test request comes from an order Sales confirmed.

- **Order** (đơn hàng): a customer's order for tests; a draft on the portal is the cart. Statuses: draft, submitted, claimed, confirmed, completed (when its report is issued); or cancelled.
- **Quotation** (báo giá), number such as `0001 26/BG-VTT`, numbered again each year: the priced offer Sales sends. Statuses: draft, sent, accepted; or declined, expired (payment deadline passed) or revised (replaced by a new version). Paying the advance in full accepts it; there is no customer signature.

## Flow

1. A customer submits a cart on the portal, or Sales creates the order. A salesperson claims it from the unclaimed queue.
2. Sales gets the Head of Sales's approval when the discount or total is above the thresholds, and sends the quotation with the advance payment request and the agreed pickup day.
3. The customer pays the advance or declines with a reason.
4. Sales confirms the order, which creates and confirms its test request with its samples and sample tests.
5. Issuing the report completes the order and gives Sales a task to start the delivery.

Only Sales changes an expected return date, with the customer's agreement. A change request (yêu cầu thay đổi) also changes a quotation or an order whose process is completed. Their task types are quotation, quotation follow-up, quotation revision and order confirmation.

## Roles

- **Sales** (nhân viên kinh doanh): claims orders, prepares and sends quotations, confirms orders, follows up customers and starts report deliveries.
- **Head of Sales** (trưởng phòng kinh doanh): sets the quotation approval thresholds and approves quotations above them.
- **Customer** (khách hàng): orders, pays, follows progress and downloads reports on the portal; never uses the assistant.

## Words people use

- **Đơn hàng**: an order. **Giỏ hàng**: the cart. **Báo giá**: a quotation.
- **Unclaimed** orders wait in the Sales queue, oldest first. The sales pipeline (phễu bán hàng) counts orders by stage: unclaimed, draft, sent and unpaid, accepted, confirmed.
