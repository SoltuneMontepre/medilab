# What is the internal due date and the safety margin, and how do I change a due date?
Keywords: internal due date, due date, safety margin, change due date, override due date, public holiday, non-working day, working calendar, settings, hạn nội bộ, số ngày dự phòng, ngày lễ, ngày trả kết quả dự kiến, cài đặt, tham số hệ thống
Sales owns the expected return date it promises the customer. A sample test's internal due date is that date minus the safety margin, 2 days by default, at the end of the company-local day. It is met when the result is submitted. The customer never sees it; the margin leaves time for result approval and report signing.

The safety margin is a setting the administrator changes. Changing it does not rewrite dates already stored.

Changing an internal due date:

1. The head of department overrides an internal due date with a reason.
2. The feasibility check only reads: it simulates the resources, explains why a date is not feasible and gives the earliest feasible date. It reserves or moves no bookings.
3. A date the head keeps even though it is not feasible stays flagged at risk and reserves no resources.

The override is kept when the expected return date changes later. Only automatic dates are recalculated, and conflicts with overrides are reported. Internal-only due date changes do not notify customers.

Non-working days and public holidays: scheduling checks testers, locations and machines against the company calendar, holidays, shifts, approved leave and unavailable intervals. A due date on a non-working day is kept and reported. The administrator keeps public holidays on the company working calendar; a public holiday marked as a working day is worked.

Source: docs/business/testing-schedule.md, docs/glossaries.md
