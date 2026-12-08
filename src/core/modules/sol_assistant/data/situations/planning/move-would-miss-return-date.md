# A move is held back because it would miss a return date
Keywords: held back, held-back move, waiting for agreement, plan revision, new return date, lịch đặt được dời, lich dat duoc doi, ngày trả kết quả dự kiến, ngay tra ket qua du kien, thay đổi ngày trả kết quả dự kiến, thay doi ngay tra ket qua du kien

## When this applies
A plan revision would move a booking so that its planned finish passes its internal due date, and so would miss an expected return date.

## What MediLab does by itself
The move is held back and its booking keeps its slot. The other moves are recalculated without it and can be applied; a revision may hold back several moves. The order and its test request show Sales how many tests a revision holds back for the customer's agreement and the day the last would finish.

## Ways out
1. **Agree a new date with the customer.** Who: Sales. Consequence: changing the expected return date recalculates the plan, and a new revision proposes the move once it fits. Needs first: the customer's agreement, recorded with the old date, the new date and the confirmation.
2. **Free capacity and recalculate.** Planned OverTime or another machine linked to the same method. Who: head of department. Consequence: the move may fit without a new date. Needs first: nothing.
3. **Outsource the test.** Who: head of department. Consequence: needs no customer agreement. Needs first: a subcontractor with the same method.

## Not allowed
- Moving the booking past its internal due date before the customer agrees.
- Another method without a revised quotation the customer agrees to.
- Showing Sales a machine, tester or time.

## Who decides
Sales asks the customer. When the customer refuses, the booking stays where it is and nothing is cancelled automatically. MediLab does not cancel part of an order yet: Sales turns to the Head of Sales, and a test that will not be done is cancelled, with its reason, by the head of its testing department or the Lab Head.

Source: docs/specs/scheduling.md §Plan revisions; docs/functional/business-flows.md §SF-10-E2, §SF-07-E1; docs/functional/laboratory_module/features/head-of-department.md §1. Work and schedule
