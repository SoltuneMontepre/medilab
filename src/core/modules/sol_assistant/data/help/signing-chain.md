# How does the signing chain work?
Keywords: approval chain, signing chain, approval level, approve, approval, signer, who signs, absent signer, backup signer, role grant, higher level, chuỗi phê duyệt, cấp phê duyệt, chữ ký, quy trình ký, vai trò có hạn, ký thay
**Approving is signing.** Both mean "I allow this to proceed and I take responsibility for it". There is no separate approval step and no separate signing step.

**The chain.** A document type that needs approval has an approval chain: ordered levels, each signed in turn by a person holding that level's role. For example, the Head of Sales signs a quotation above the approval thresholds, the Head of Department approves a test result and the Lab Head signs a test report. Invoices have no chain.

**Rules:**

- A person signs at most one level of a document version. The only exception is a Head of Department approving a result they entered.
- The Lab Head approves the results of every department, except those they entered. Other people who entered a result cannot approve it.
- A document keeps the chain levels it had when its signing process started, at its first signature or rejection. A chain changed later applies only to signing processes started afterwards.

**When a signer is absent:**

- A level can be signed by any holder of its role, or by a holder of a higher level's role in the same chain, in their own name. The responsibility moves to the person who signs, and they then sign no other level of that document version.
- When no holder of the top level is available, an administrator gives its role to a backup for a limited time. The grant is recorded in the audit trail and the role is removed when the time ends.
-
**After the last level.** Once the final level signs, the document is fully signed. A test report is then digitally signed with the laboratory's certificate before it is issued, unless digital signing is turned off in Laboratory settings.

Source: docs/business/approval-and-signing-chain.md, docs/functional/shared.md
