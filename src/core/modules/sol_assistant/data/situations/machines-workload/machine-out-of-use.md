# A machine is out of use and has bookings
Keywords: machine down, under repair, calibration expired, maintenance overdue, no usable machine, downtime, máy, may, hiệu chuẩn, hieu chuan, bảo trì, bao tri, ngừng máy, ngung may, lịch sử bảo trì máy, lich su bao tri may

## When this applies
A machine is under repair, retired, has downtime, has no valid calibration or is overdue for maintenance, while bookings that have not started are scheduled on it, and no other machine is linked to their method.

## What MediLab does by itself
The bookings the machine can no longer take return to the plan, and the tester and head are notified. The plan moves the work to another machine linked to the same method when one is available; without one, the work stays unplaced, flagged at risk with the bottleneck "no usable machine". Draft and sent orders that need the machine change their answers at once.

## Ways out
1. **Bring the machine back into use.** Record a valid calibration or completed maintenance. Who: administrator, or the Lab Head for a calibration. Consequence: the plans that use the machine are recalculated at once. Needs first: after a repair, a calibration or maintenance record dated after it.
2. **Outsource the work.** Who: head of department. Consequence: needs no customer agreement. Needs first: a subcontractor with the same method.
3. **Add machine.** A new machine linked to the method. Who: whoever may create machines, and the Lab Head. Consequence: the plans are recalculated. Needs first: nothing.

## Not allowed
- Booking a machine without valid calibration, overdue for maintenance, under repair or retired; warnings never override this.
- Archiving a machine with proposed, scheduled or running bookings.
- Another method without a revised quotation the customer agrees to.

## Who decides
The head of department reviews the unplaced work. Sales informs the customer when the expected return date is affected.

Source: docs/functional/business-flows.md §SF-05; docs/specs/scheduling.md §Machine changes, §Bottlenecks, §Warnings; docs/functional/laboratory_module/features/admin.md §2. Machines and chemicals; docs/functional/laboratory_module/features/lab-head.md §12. Full schedule (US-LH16, US-LH17)
