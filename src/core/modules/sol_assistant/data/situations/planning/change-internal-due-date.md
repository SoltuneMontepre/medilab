# The internal due date cannot be met
Keywords: internal due date, change due date, due date override, keep at risk, hạn nội bộ, han noi bo, số ngày dự phòng, so ngay du phong, ngày trả kết quả dự kiến, ngay tra ket qua du kien

## When this applies
A sample test cannot finish by its internal due date: its expected return date minus the safety margin, 2 working days by default, at the end of the company-local day.

## What MediLab does by itself
The test is flagged at risk. A changed expected return date recalculates only automatic due dates and reports a conflict with an override later than the automatic date. The open testing task's deadline follows the test's due date. A due date on a non-working day is kept and reported. Checking a date only reads: it moves and reserves nothing.

## Ways out
1. **Change the internal due date.** Who: head of the department testing it. Consequence: the date check finds a free slot or moves that keep other tests in time, or gives reasons and the earliest feasible date; the override stays until cleared. Needs first: a reason, before the result is entered.
2. **Keep a date that fails the check.** Who: head of department. Consequence: the test stays flagged at risk and nothing is reserved. Needs first: a reason.
3. **Agree a new expected return date.** Who: Sales. Consequence: automatic due dates follow it. Needs first: the customer's agreement, recorded with the old date, the new date and the confirmation.

## Not allowed
- An override changing the expected return date.
- Showing the customer an internal due date.
- Approving a tester's slot that ends after the due date before the head moves the date.

## Who decides
The head of the test's department, or the Lab Head in any department, decides the internal date. Sales decides the expected return date with the customer. When the customer refuses, MediLab does not cancel part of the order yet: Sales turns to the Head of Sales, and the head of the department cancels a test that will not be done, with its reason.

Source: docs/specs/scheduling.md §Dates, §Feasibility check, §Bookings; docs/functional/business-flows.md §SF-07-A3, §SF-07-E1; docs/functional/laboratory_module/features/head-of-department.md §1. Work and schedule; docs/functional/laboratory_module/features/lab-head.md §5. Work of every department
