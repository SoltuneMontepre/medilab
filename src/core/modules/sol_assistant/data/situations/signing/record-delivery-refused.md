# Recording a report's delivery is refused
Keywords: Record Delivery refused, cannot record delivery, report not on Reports to Deliver, delivery not started, posting task claimed by someone else, who received the report, handover time, report not issued, already sent, giao phiếu kết quả, nhiệm vụ gửi phiếu, nhân viên giao nhận mẫu, giao phieu ket qua, nhiem vu gui phieu, nhan vien giao nhan mau

## When this applies
Sample delivery staff record that a report was collected in person or posted, and **Record Delivery** is refused, or the report is not listed under **Reports to Deliver**.

## What MediLab does by itself
- Issuing the report gave the order's salesperson, or the Sales queue, a Report delivery task to start its delivery.
- Starting a postal delivery created one posting task in the queue of sample delivery staff.
- An e-mail delivery is recorded when Sales starts it and is never recorded by staff.

## Ways out
1. **Sales starts the delivery.** Who: Sales; without E-commerce, the staff who may deliver reports. Consequence: an in-person or postal delivery is listed under **Reports to Deliver**. Needs first: the report is issued and not held back for payment.
2. **The claimer records a postal delivery.** Who: the staff member who claimed its posting task. Consequence: the task is done, and the report and its request are Sent to Customer. Needs first: the posting task is claimed.
3. **Complete the confirmation.** Enter who received the report and when it was handed over or posted. Who: staff with the permission to deliver reports. Consequence: the delivery is recorded. Needs first: a time that is not in the future and not before the report was issued.

## Not allowed
- A report not yet issued, including one pending digital signing, cannot be delivered.
- A report already sent cannot be delivered again.
- With E-commerce, sample delivery staff cannot start a delivery.

## Who decides
Sales starts the delivery and chooses its method and recipient.

Source: docs/functional/laboratory_module/features/sample-delivery-staff.md §Delivering reports; docs/functional/ecommerce_module/features/sales.md §Report delivery; docs/specs/test-reports.md §Changes, locks and issuance; docs/functional/business-flows.md §WF-06
