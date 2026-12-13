# How do I approve or reject a plan revision?
Keywords: plan revision, approve plan, reject plan, scheduling plan, recalculate plan, combine runs, schedule diff, phương án xếp lại lịch, duyệt kế hoạch, kế hoạch lịch thử nghiệm, lịch đặt được dời, lần chạy máy
A plan revision is a recalculation that moves scheduled bookings, such as when urgent work needs a slot that others hold, or when the plan proposes combining runs of one method so machines run fewer times. Recording OverTime also recalculates the plan and gives you a new revision to approve.

A revision lists every moved booking with its new slot, internal due date and expected return date. Its schedule diff shows each move from its old slot to its new one as safe, at risk or in conflict. A booking of another department on the same machine shows only that the machine is taken.

What you decide:

- Approve: the moves of your department are applied, and their testers are notified once. You approve only your own department's moves; the Lab Head may approve them too.
- Reject: your department's bookings stay in their slots. Urgent work that needed the room stays unplaced, with its deadline risk shown, until you free capacity or outsource it.

Rules that always hold:

- A running booking is never moved.
- A booking placed or moved by hand is pinned and is never moved; the conflict is reported instead.
- A move whose planned finish passes its internal due date is held back, and its booking keeps its slot, until Sales records the customer's agreement to a new date. The other moves are recalculated without it and can be applied.

For a revision that combines runs, approving recalculates first and opens the new revision if the result changed. Applying moves every booking or none. A rejected combination is not proposed again while its runs stand where they are.

Source: docs/functional/laboratory_module/features/head-of-department.md, docs/business/testing-schedule.md
