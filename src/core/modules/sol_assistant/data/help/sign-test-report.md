# How do I review and sign a test report as Lab Head?
Keywords: sign report, review report, reject report, test report, signing task, report PDF, final review, self-approved results, ký phiếu kết quả, phiếu kết quả, bản PDF chờ duyệt, bản nháp phiếu kết quả, giám đốc, quy trình ký, chữ ký số, căn cứ, quy tắc quyết định, decision rule, basis
Samples have no sign-off of their own. When every sample test of a test request is approved or cancelled, the system creates the draft report and a signing task for the Lab Head. A request whose results are not all approved has no report waiting for you.

Nobody edits the draft.

To review and sign:

1. Open the signing task and review the prepared PDF, its approved results and any requested regulation basis. Each sample prints its test type, the groups of its reported parameters. Beside each compared sample's conclusion, the PDF prints its basis, the regulation with the document that issued it and the clauses that set its limits, and the decision rule: a result passes when its measured value is within the limit, without taking measurement uncertainty into account.
2. Review results a Head of Department approved themselves; there is no separate Lab Head result-approval step.
3. With ONLYOFFICE, you may choose another available template version, which prepares a new PDF to review. This is not possible once any level has signed.
4. Sign the report, or reject it with a reason and the results to check again.

A mismatch with the approved data blocks signing. If a regulation expired during testing, you confirm the applicable basis before the report's conclusion can be issued.

When you reject a report, the named results go back to their head of department's approval: their approvals are withdrawn while the signatures that sent them stand, the head is told your reason, and the samples and request wait for approval again. The head approves each again or rejects it to the tester. Once they are approved again, you review the new PDF in the same signing task. Rejecting without a reason or without naming a result is refused.

After the final approval, the prepared PDF is digitally signed when signing is on, stored, and the report is issued with its official number.

With digital signing on, signing asks for no authenticator code: the PDF goes straight to VNPT SmartCA, and on Medilab Mobile the VNPT SmartCA app opens on the signing. Only when VNPT SmartCA fails, because it cannot be reached, does not answer in time, answers an error or the laboratory has no valid certificate, are you asked for a code of your signing authenticator, unless you gave one in the last minutes. The report is then issued at once with your signature in MediLab and no digital signature, and it is not digitally signed later; the audit trail records VNPT SmartCA's error. A signing the certificate holder refused in the VNPT SmartCA app, or did not confirm there in time, asks for no code: the approvals are kept and the report stays Pending Digital Signing until signing is retried.

A report already Pending Digital Signing can be issued the same way on the web with **Issue with Signing Code**, beside **Retry Digital Signing**, unless its signing waits in the VNPT SmartCA app or the holder refused it there. Its signing task stays in your to-do list until the report is issued.

On Medilab Mobile you can view the PDF, sign, and reject with a reason and the results to check again.

Source: docs/functional/laboratory_module/features/lab-head.md, docs/specs/digital-signing.md
