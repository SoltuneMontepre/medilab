# What is a task?
Keywords: task, tasks, task type, waiting work, assigned, in progress, done, cancelled, reassign, move task, reason, nhiệm vụ, công việc, đầu việc, loại nhiệm vụ, giao việc, chuyển nhiệm vụ
A task is work waiting for someone, with a deadline. Every step that waits on a person is a task, so nothing waits where nobody sees it. A task has its own chatter and attachments, and it is assigned to one internal user.

**Task types.** Each kind of task, such as sample collection, testing a parameter or signing a document, is a task type. A task type says what creates its tasks, where new tasks go and the default deadline when the document gives none. Administrators choose where new tasks go and the default deadline.

**Who owns a task.** Every task belongs to a department, a role or the administrators, also while it is assigned to a person. When nobody there holds or claims it, it stays unassigned in that queue and administrators are notified.

**How tasks are created.** The system creates a task when its event happens, such as a sample being received. People with the task permissions can also create a task by hand and assign it with a deadline.

**Statuses.** Every task goes through the same statuses: open, assigned, in progress, then done or cancelled.

**Duration.** A task records when it was first assigned to a person, by claiming or by an assignment, and, once done, the minutes from then to its completion. Moving it to another person keeps the first time.

**When a task is done.** A task created by the system is done when its work is done, such as when the result it asked for is submitted. A task created by hand is marked done by its assignee. Done tasks move to the person's completed list.

**Reassigning.** Moving a task to another department, or an assigned task to another person, needs a reason, which is kept on the task and in the audit trail. A testing task cannot move out of the department of its test's way of testing. The new assignee is notified, with the reason, unless they assigned it to themselves.

Source: docs/functional/shared.md
