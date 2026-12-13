# Someone asks me to sign in another person's name
Keywords: sign for someone else, sign on behalf, sign for my boss, use their account, use their phone, use their code, sign in another name, chữ ký, cấp phê duyệt, vai trò có hạn, chu ky, cap phe duyet, vai tro co han

## When this applies
A person is asked to give a signature in another person's name, with that person's account, phone or authenticator code, usually because they are away.

## What MediLab does by itself
Every signature records the signed-in user as the signer, with their role, level and time, and copies the signer's own signature image. Signing asks for a code from the signer's own signing authenticator, at most once per confirmation window on the same browser or phone.

## Ways out
1. **Sign in your own name.** Who: a holder of the level's role, or of a higher level's role in the same chain. Consequence: the responsibility moves to you, and you sign no other level of that document version. Needs first: nothing.
2. **Give the top level's role to a backup.** Who: an administrator, on the person's **Roles Until a Date** page. Consequence: the backup signs in their own name until the role's last day ends; both changes are in the audit trail. Needs first: no holder of the top level is available.

## Not allowed
- Nobody signs on another person's behalf.
- Nobody else, an administrator included, sets, replaces or sees a person's signature image.
- The signing authenticator's secret is never shown again and never read by anyone, an administrator included.

## Who decides
The holders of the level's role, or of a higher level's role, sign in their own name. For the top level, an administrator gives the role to a backup.

Source: docs/business/approval-and-signing-chain.md §Approval and signing chain; docs/functional/shared.md §SH-04; docs/specs/signatures.md §The person's signature, §Signing authenticator, §Signing confirmation; docs/specs/permissions.md §Person
