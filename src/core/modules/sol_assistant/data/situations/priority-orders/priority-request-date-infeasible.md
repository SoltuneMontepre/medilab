# The customer's priority date cannot be met
Keywords: priority date cannot be met, requested date infeasible, earliest date, earliest feasible date, Use earliest date, cannot finish before the date, priority request, yêu cầu ưu tiên, yeu cau uu tien, không kịp, khong kip, ngày khách yêu cầu, ngay khach yeu cau, ảnh hưởng đến lịch, anh huong den lich

## When this applies
**Check schedule** answers that the requested date cannot be met: no simulation of the order finishes it by that date, neither as ordinary work, nor ahead as urgent work, nor with scheduled bookings moved.

## What MediLab does by itself
The order shows the earliest date the laboratory can meet and the reason group: the laboratory cannot finish before the date, or a measurement past its end holds a machine without an approved end. The check reserves and moves nothing. The request cannot be accepted, and the quotation shows no **Send quotation** while the request is undecided.

## Ways out
1. **Offer the earliest date.** **Use earliest date** makes it the customer's requested date. Who: Sales. Consequence: the customer is to agree to that date; changing the requested date clears the earlier answer. Needs first: nothing.
2. **Ask for a review before declining.** **Ask Head of Laboratory** sends the request to the Lab Head under **Priority Reviews**. Who: Sales. Consequence: the Lab Head approves it, or refuses it with a note to Sales; approving moves nothing. Needs first: nothing.
3. **Decline priority.** Who: Sales. Consequence: the request is decided and no priority surcharge line is added. Needs first: nothing.

## Not allowed
- Accepting a request that cannot be met.
- Taking a date the laboratory cannot meet as the expected return date.
- Sending the quotation while the request is undecided.

## Who decides
Sales decides. The Lab Head reviews the request only when Sales asks.

Source: docs/functional/ecommerce_module/features/sales.md §2. Quotation (Priority order); docs/specs/scheduling.md §Priority requests; docs/functional/business-flows.md §SF-07-E2; docs/functional/laboratory_module/features/lab-head.md §5. Work of every department (Priority requests)
