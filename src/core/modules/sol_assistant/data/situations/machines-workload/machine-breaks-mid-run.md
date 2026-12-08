# A machine broke down or lost calibration during my measurement
Keywords: machine breakdown, broken machine, lost calibration, interrupted result, interrupted measurement, retest, máy, may, hiệu chuẩn, hieu chuan, sửa chữa máy, sua chua may, kết quả thử nghiệm, ket qua thu nghiem

## When this applies
A machine breaks down or loses calibration while a booking on it is running.

## What MediLab does by itself
The booking ends, becomes done and frees the machine. The data recorded so far is kept as an interrupted result, and the tester and the head are notified. The sample test stays in testing. The result is not sent for approval until it is assessed as usable.

## Ways out
1. **Assess it as usable.** Who: head of the department that tested it. Consequence: the result can then be sent for approval. Needs first: nothing.
2. **Assess it as needing a retest.** Who: head of the department that tested it. Consequence: the plan proposes a new booking for a new result, by the method of the interrupted measurement; the interrupted result stays on record. Needs first: nothing.
3. **Assess it as needing more sample.** Who: head of the department that tested it. Consequence: the result is not sent for approval. Needs first: nothing.

## Not allowed
- A retest on another machine that is not linked to the same method.
- A machine under repair getting a booking, or returning to in use after a repair without a calibration or maintenance record dated after it.
- Changing the method the customer accepted.

## Who decides
The head of the department that tested the sample, or the Lab Head in any department, assesses the interrupted result. The tester runs the retest when one is needed.

Source: docs/specs/scheduling.md §Interruptions, §Plan, §Bookings; docs/functional/business-flows.md §SF-05-E2; docs/functional/laboratory_module/features/head-of-department.md §1. Work and schedule; docs/functional/laboratory_module/features/lab-head.md §5. Work of every department; docs/functional/laboratory_module/features/admin.md §2. Machines and chemicals; docs/functional/laboratory_module/features/tester.md §2. Results; docs/business/testing-schedule.md
