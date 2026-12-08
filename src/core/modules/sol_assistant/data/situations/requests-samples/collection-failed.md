# The customer hands nothing over on a collection trip
Keywords: collection failed, failed collection, nobody at the site, samples not ready, customer not there, no samples collected, Collection failed, another collection, không lấy được mẫu, khong lay duoc mau, chuyến lấy mẫu, chuyen lay mau, nhân viên giao nhận mẫu, nhan vien giao nhan mau, nhân viên kinh doanh, nhan vien kinh doanh

## When this applies
Sample delivery staff are on a collection trip and the customer hands nothing over, such as when nobody is at the site or the samples are not ready. The trip has no signed handover record.

## What MediLab does by itself
Once **Collection failed** is recorded, the trip's samples go back to expected, its draft handover record is deleted, the collection task is cancelled with the reason, and the order's salesperson is notified to arrange another collection.

## Ways out
1. **Record the failed collection.** Staff record **Collection failed** (Không lấy được mẫu) in Medilab Mobile or on the test request the task opens. Who: the staff member who claimed the task. Consequence: the samples wait for another collection and the salesperson is notified. Needs first: a reason, and no signed handover record on the trip.
2. **Arrange another collection.** Sales schedules a new collection task on the order from an appointment agreed with the customer. Who: the order's salesperson. Consequence: a new task waits in the shared queue of sample delivery staff, who are notified. Needs first: the failed collection is recorded, so the order has no open collection task.

## Not allowed
- **Collection failed** without a reason is refused, and it is not offered once the trip has a signed handover record.
- Cancelling the task in any other way is refused while a signed record lists a sample of the trip that has not arrived.
- Nobody marks a collection task done by hand.

## Who decides
The order's salesperson, who is notified and arranges another collection with the customer.

Source: docs/functional/business-flows.md §WF-02-E6; docs/functional/laboratory_module/features/sample-delivery-staff.md §1. Collecting samples
