# A task waits in a queue and nobody claims it
Keywords: nobody claims, unclaimed task, unassigned task, task stuck in queue, role nobody holds, collection not claimed, last holder archived, hàng đợi, hang doi, nhiệm vụ, nhiem vu, loại nhiệm vụ, loai nhiem vu, vai trò, vai tro, quản trị viên, quan tri vien

## When this applies
A task routed to a department, a role or the administrators stays unassigned because nobody there holds or claims it, such as a task whose role nobody holds.

## What MediLab does by itself
- When the task starts waiting, the people who can claim it from the queue are notified, except the person whose action put it there; a testing task sends no such notice.
- When nobody there holds or claims it, it stays unassigned in that queue and administrators are notified.
- A sample collection task nobody has claimed a day before its appointment is raised with the order's salesperson.
- Archiving the last holder of a role that an active task type routes to shows a warning.

## Ways out
1. **Assign the task to a person.** Who: a person with the task permissions, such as the head of department for their department's queue. Consequence: the assignee is notified, unless they assigned it to themselves. Needs first: nothing.
2. **Give someone the role.** Who: administrator. Consequence: the new holder can claim the tasks waiting in that role's queue. Needs first: nothing.
3. **Route the task type elsewhere.** Administrators choose where new tasks of a task type go and their default deadline. Who: administrator. Consequence: new tasks go there; existing tasks stay where they are. Needs first: nothing.

## Not allowed
- A person cannot claim an unassigned task of another department.
- Administrators neither create nor remove task types.
- Only administrators give roles.

## Who decides
The administrators, who are notified of the unclaimed task and give roles; for a department queue, also its head of department.

Source: docs/functional/shared.md §SH-10 Tasks and to-do list; docs/functional/laboratory_module/features/sample-delivery-staff.md §1. Collecting samples; docs/specs/permissions.md §Person
