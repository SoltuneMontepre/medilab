# Lab head

The lab head keeps the list of parameters each person may test, signs reports and holds every permission of the [head of department](head-of-department.md), on every department.

## Parameter authorizations

- Adds, changes and removes the parameters each person is authorized to test. Nobody else changes them; every internal user reads them.
- Removing an authorization keeps the person's existing assignments and bookings, but they are no longer assigned, claim or are booked for that parameter.

## Testing work

- Holds each permission of the head of department on every record instead of their department's: samples, sample tests, sample handovers, sample portions, results, tasks, machine bookings, OverTime, plan revisions, subcontract dispatches, laboratory folders, laboratory file signatures and signatures.
- Assigns the tasks of every department, and moves a task to another person or department with a reason. Claims the testing task of any department's sample test they are authorized to test. Anyone who assigns the tasks of every department claims them the same way.
- Approves, moves and cancels the machine bookings of every department, approves or refuses, with a reason, the moves testers ask for their reserved bookings, which nobody else decides, and approves or rejects the moves of its plan revisions. Anyone who edits the bookings of every department pulls a scheduled booking or a whole run earlier on the planning board; a head of department does not.
- Approves and rejects the results of every department, except the results they entered, changes a due date or priority, asks for a sample again, creates a sample's folders and assesses an interrupted result.

## Test reports

- Signs a test report at the last level without an authenticator code while digital signing is on, and issues it with their code when VNPT SmartCA fails. Issues a report pending digital signing with **Issue with Signing Code**, which only a holder of the Lab Head role of the report's last level who may sign reports sees.

## Accreditation

- Unlocks, with a reason, the in-house sample tests of every department that are outside the accreditation scope. Nobody else unlocks them but the administrator, who holds every permission; everyone who reads a sample test reads who unlocked it and why.

## Subcontractors

- Adds a subcontractor's ways of testing, with their sample types, from its Parameters tab and changes them there, without editing the subcontractor.

## Priority reviews

- Reads every priority review of an order and the changes it lists, and approves or refuses it. Nobody else reads them: Sales sees only the impact, the review's status and its note on the order.

## Testing statistics

- Reads the testing statistics of every department.

## Onboarding

- Starts, cancels and reviews collection runs, and accepts, edits, rejects and reopens staged records.
- Creates and edits the accreditation certificates, testing fields, testing methods, sample types, test parameters, ways of testing and the sample types of ways of testing that accepting changes, and creates the scope lines it adds to a certificate, but does not archive or delete them.
- Never sees the sources.

## Related documents

- [Security](../readme.md)
- [Head of department](head-of-department.md)
- [Lab head parameter authorization](../../functional/laboratory_module/features/lab-head.md#2-parameter-authorization-us-lh04)
- [Lab head work of every department](../../functional/laboratory_module/features/lab-head.md#5-work-of-every-department-us-lh07-to-us-lh09)
