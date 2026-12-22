# A signed report stays in Pending Digital Signing
Keywords: Pending Digital Signing, digital signing failed, VNPT SmartCA down, confirm in VNPT SmartCA app, xác nhận ký số, refused in VNPT SmartCA app, từ chối ký số, tu choi ky so, Retry Digital Signing, report not issued, certificate expired, certificate revoked, chữ ký số, chứng thư số, phiếu kết quả, chu ky so, chung thu so, phieu ket qua

## When this applies
The last level signed a test report while digital signing is on, and VNPT SmartCA is unavailable or cannot complete the signing, the certificate holder did not confirm the signing in the VNPT SmartCA app in time (60 seconds on the web, until the request expires when the report was signed on Medilab Mobile) or refused it there, or the laboratory has no valid certificate. The app shows the report number and the customer's name for each signing.

## What MediLab does by itself
- When VNPT SmartCA fails as the Lab Head signs, rather than a refusal or a signing not confirmed in time, the Lab Head is asked for a code of their signing authenticator instead, and the report is issued at once without a digital signature; it does not wait here.
- Otherwise the approvals and the reviewed PDF stand; the report is **Pending Digital Signing** and unissued, and the user is told on the screen.
- Signed on Medilab Mobile, the signing is sent to the VNPT SmartCA app without waiting: the phone opens the app on it and checks it when the holder comes back, and each run of the signing job checks it too, so the report is issued once the holder confirmed it even when the phone never checks. A request that expires is retried like an outage.
- The signing job retries the same stamped PDF with a growing delay, up to 8 attempts; an item that fails for good alerts the administrator.
- A signing the certificate holder refused in the app is never retried by itself: its item fails at once, which alerts the administrator, and the person who approved, retried or printed is told the holder refused. Administrators are also alerted when the certificate nears its end, expires or is revoked.
- Until it is issued, the report cannot be delivered or downloaded by the customer, sends no release notification and replaces no earlier report.
- The Lab Head's signing task of the report stays open in their to-do list until the report is issued, and is done then.

## Ways out
1. **Retry Digital Signing.** Try again now from the report; printing it also tries again. A request sent from Medilab Mobile that still waits for the holder is checked instead, and the person is told when it is not confirmed yet. Without automatic signing, the certificate holder confirms the new request in the VNPT SmartCA app within 60 seconds. After a refusal this is the only way the holder is asked again. Who: a person who opens the pending report. Consequence: the retry checks that the report is still pending, its last level still signed and its PDF still current; a failure leaves it pending. Needs first: nothing.
2. **Issue with Signing Code.** Issue the report with the Lab Head's signature in MediLab and no digital signature, without asking VNPT SmartCA again. Who: the Lab Head who may sign the report's last level; others do not see the button. Consequence: after a code of their signing authenticator, unless they gave one in the last minutes, the stamped PDF is stored and the report issued and the customer told; queued signing stops, the report is never digitally signed later and the audit trail records VNPT SmartCA's last error. Needs first: the prepared PDF still current, no signing waiting in the VNPT SmartCA app and no refusal by the holder there.
3. **Refresh the certificates.** Who: administrators, from the certificates list. Consequence: signing uses the valid certificate that stays valid longest. Needs first: a valid certificate at VNPT SmartCA.
4. **Turn digital signing off.** Who: the administrator, in the Laboratory settings. Consequence: the report is issued at its next retry with its stamped PDF, without a digital signature. Needs first: nothing.

## Not allowed
- Nothing is shown as digitally signed unless VNPT SmartCA confirmed it.
- A signing the certificate holder refused in the VNPT SmartCA app is not issued with a signing code.
- A retry never picks up a newer template, DOCX or business record.

## Who decides
The Lab Head, for issuing with their signing code; the administrator, for the certificate and the digital signing setting.

Source: docs/functional/business-flows.md §WF-06-E1; docs/specs/digital-signing.md §Certificate, §Signing on Medilab Mobile, §Outage and retry, §Test reports; docs/specs/test-reports.md §Changes, locks and issuance; docs/functional/shared.md §SH-04
