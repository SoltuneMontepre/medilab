# A report delivery was recorded by mistake
Keywords: revoke delivery, delivery recorded by mistake, wrong delivery, undo delivery, Revoke Delivery, Sent to Customer, wrong recipient, report not delivered, giao phiếu kết quả, đã gửi khách hàng, đã phát hành phiếu, nhiệm vụ gửi phiếu, nhân viên giao nhận mẫu, giao phieu ket qua, da gui khach hang, da phat hanh phieu, nhiem vu gui phieu, nhan vien giao nhan mau

## When this applies
An in-person or postal delivery of an issued report was recorded by mistake, and the report and its test request show **Sent to Customer**.

## What MediLab does by itself
Nothing until the delivery is revoked. The audit trail keeps the recorded delivery and its revocation.

## Ways out
1. **Revoke Delivery.** Use it on the report. Who: the person who recorded the delivery. Consequence: the report is Issued again and back on the list waiting for delivery, its test request is Reported, and who received it and when are cleared; a postal delivery goes back to the staff member who claimed its posting task. Needs first: no change request was raised on the report and no replacement was issued.
2. **Record the delivery again.** Use **Record Delivery** once the report has reached its recipient. Who: staff with the permission to deliver reports; for a postal delivery, the staff member who claimed its posting task. Consequence: the report and its request are Sent to Customer again. Needs first: the delivery was revoked.

## Not allowed
- Nobody but the person who recorded a delivery revokes it; the action is hidden from others.
- An e-mail delivery cannot be revoked, because the e-mail has reached its recipient.
- Revoking after a change request was raised on the report, or after its replacement was issued, is refused.
- Revoking leaves the signed report as it is.

## Who decides
The person who recorded the delivery.

Source: docs/functional/laboratory_module/features/sample-delivery-staff.md §Delivering reports; docs/specs/test-reports.md §Changes, locks and issuance; docs/functional/shared.md §SH-07; docs/functional/laboratory_module/overview.md §Test report; docs/functional/business-flows.md §WF-06-A1
