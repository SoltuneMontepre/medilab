# The head rejected a version of my result file
Keywords: file version rejected, result file rejected, rejection reason, corrected version, result folder, phiên bản tệp, phien ban tep, tệp phòng thí nghiệm, tep phong thi nghiem, thư mục của mẫu, thu muc cua mau, trưởng phòng, truong phong, chữ ký, chu ky

## When this applies
A signer of the laboratory-file chain, such as the head of department, rejected the current version of a file in a sample's result folder, with a reason.

## What MediLab does by itself
- The person who saved the version is told why, once for each round; the notice names the folder.
- The version stays in the file's history, shown as rejected.
- The rejection is recorded in the audit trail on the version.

## Ways out
1. **Save a corrected version.** Save the corrected file in the result folder; Medilab Sync uploads it. Who: tester. Consequence: the new version starts unsigned and is reviewed and signed; the rejected version keeps its rejection. Needs first: the folder takes uploads.
2. **Withdraw the rejection.** Who: the signer who rejected it. Consequence: withdrawing the last one leaves the version unsigned, and the next signatures start a new round. Needs first: every signature or rejection given after theirs is withdrawn, and no test report for the sample is issued yet.

## Not allowed
- Rejecting a version without a reason.
- Signing or rejecting any version but the current one of a file in a result folder.
- The person who saved a version signing it; they may reject it.
- Withdrawing a signature or rejection once a test report for the sample is issued.

## Who decides
A member of the folder who sees its sample, holds the sign permission of file versions and the role of the next level of the chain; at a same-department level, a person of any department that tested the sample. For results this is the head of department.

Source: docs/functional/business-flows.md §WF-04-E5; docs/functional/laboratory_module/features/head-of-department.md §4. Laboratory files; docs/specs/laboratory-files.md §Signing versions; docs/business/approval-and-signing-chain.md
