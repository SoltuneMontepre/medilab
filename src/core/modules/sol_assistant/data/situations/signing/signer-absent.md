# The person who should sign is away
Keywords: signer absent, signer away, signer on leave, nobody to sign, backup signer, role until a date, Roles Until a Date, cấp phê duyệt, vai trò có hạn, cap phe duyet, vai tro co han

## When this applies
A document waits for a signature at a level of its approval chain, such as a result for its head of department or a test report for the Lab Head, and the person expected to sign is not available.

## What MediLab does by itself
Overdue signing tasks remind their assignees. The document waits at its level until someone allowed to sign it does.

## Ways out
1. **Another holder of the level's role signs.** Who: any holder of the level's role. Consequence: they sign in their own name, and the responsibility moves to them. Needs first: nothing.
2. **A holder of a higher level's role signs.** Who: a holder of a higher level's role in the same chain. Consequence: they sign in their own name and then sign no other level of that document version. Needs first: nothing.
3. **The Lab Head approves the result.** Who: Lab Head. Consequence: the result is approved as by its head of department. Needs first: the Lab Head did not enter the result.
4. **Give the top level's role to a backup.** Who: an administrator, on the person's **Roles Until a Date** page. Consequence: the backup holds the role until its last day ends, when it is removed; giving and removing it are both in the audit trail. Needs first: no holder of the top level is available.

## Not allowed
- Nobody signs on another person's behalf.
- A person signs at most one level of a document version, except a head of department approving a result they entered.

## Who decides
Whoever signs does so in their own name. An administrator decides on a backup.

Source: docs/business/approval-and-signing-chain.md §Approval and signing chain; docs/functional/shared.md §SH-04; docs/specs/permissions.md §Person; docs/functional/laboratory_module/features/lab-head.md §Work of every department
