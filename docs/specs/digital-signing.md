# Digital signing

Stories: SH-04

## Goal

A fully signed document prints as a PDF that VNPT SmartCA digitally signed with the laboratory's certificate, stored once and returned on every download. A document still under approval prints as a marked draft. Anyone can check a signed PDF on a public page, and anyone holding a test report opens its original from the QR code it prints. An outage of VNPT SmartCA never loses the approval: the signing waits and is retried.

## Design

### Certificate

- The laboratory's certificate is a `medilab.signing.certificate` read from VNPT SmartCA: the serial number SmartCA reports for it, which each signing names, its subject, issuer, validity and certificate chain, leaf first. Certificates are not created or edited on the screen.
- The daily job `digital_signing.certificates` reads the account's certificates from VNPT SmartCA and updates the records; administrators can also refresh them from the certificates list. A certificate is `valid`, `expired` once its validity ends, or `revoked` when VNPT SmartCA reports it as not active.
- Signing uses the valid certificate that stays valid longest. Without one, digital signing stops until a valid certificate is read.
- The same job alerts administrators through the mandatory `signing_certificate.alert` event, which ships with the administrator role as its recipient: once when a certificate comes within `sol_laboratory.signing_certificate_alert_days` days of the end of its validity, 30 by default, once when it expires and once when it is revoked. The expiry alerts are skipped while another valid certificate stays valid past that horizon.

### VNPT SmartCA

- The integration account comes from `VNPT_SMARTCA_CLIENT_ID` and `VNPT_SMARTCA_CLIENT_SECRET`, and the subscriber who holds the certificate from `VNPT_SMARTCA_USER_ID`, the CCCD or tax code SmartCA knows them by. `VNPT_SMARTCA_URL` is the gateway, `https://gwsca.vnpt.vn/sca/sp769` by default and `https://rmgateway.vnptit.vn/sca/sp769` for VNPT's test environment. They are read from the environment when a call is made, never stored on a record and never written in the log.
- `VnptSmartcaClient._post` is the only method that opens a connection. The client reads the subscriber's certificates (`/v1/credentials/get_certificate`) and signs the hex SHA-256 hash of the signed attributes with the certificate's serial number. An HTTP error, a timeout, an answer whose `status_code` is not 200, a body without the expected value or a missing variable raises `VnptSmartcaError`.
- With `VNPT_SMARTCA_PASSWORD` and `VNPT_SMARTCA_TOTP_SECRET`, the subscriber's password and the base32 key of their authenticator, a SmartCA TH subscription signs at once: the client sends the hash with the current authenticator code (`/v2/signatures/sign`) and confirms the transaction with the activation data it returns (`/v2/signatures/confirm`), which answers with the signature.
- Without them, SmartCA asks the certificate holder to confirm the signing in the VNPT SmartCA app (`/v1/signatures/sign`), which answers with the transaction's `tran_code`, which opens it in the app, and how many seconds it waits for the confirmation, `expired_in`. The app shows `transaction_desc` and `doc_id` as plain text: the description is the document's name, for a test report "<report number> – <customer name>" with the customer's name cut so the text stays within 100 characters, and `doc_id` is the document's name in unaccented letters, digits, underscores, hyphens and spaces. The client checks the transaction by the id it sent (`/v1/signatures/sign/<transaction_id>/status`), which answers the signature once confirmed, `PENDING`, `REJECTED` or `EXPIRED`. Signing waits by checking every 3 seconds for up to 60 seconds, so the wait and the report's rendering stay within the 100 seconds Cloudflare keeps a request open; a signing that SmartCA reports as `EXPIRED`, or that is not confirmed by then, counts as an outage and is retried, which sends a new request to the app.
- A signing the certificate holder refused in the app, which SmartCA reports as `REJECTED`, stops the wait at once and raises `VnptSmartcaRejected`, a `VnptSmartcaError` that is never retried automatically.
- A certificate SmartCA reports as `Đang hoạt động`, or without a status, is valid until its expiry; any other status makes it revoked.

### Signing on Medilab Mobile

A signing completed on [Medilab Mobile](medilab-mobile.md#test-reports) does not wait for the certificate holder's confirmation in the VNPT SmartCA app, so the phone opens the app on the transaction at once. SmartCA TH signing and the web wait as above.

- Completing a document's approval chain from the phone, in app-confirmation mode, adds the signature field to the unsigned PDF, sends the hash of its signed attributes (`/v1/signatures/sign`) and keeps a `medilab.signing.transaction` for the document version: the prepared PDF, the offsets of its signature contents, the signed attributes, the SHA-256 of the unsigned PDF, the certificate, the transaction id, `tran_code` and when SmartCA stops waiting, `expired_in` seconds after sending. An `integration` audit entry on the document records the request. Sending again for the same version replaces the transaction; a send VNPT SmartCA fails is queued as an outage.
- Checking the transaction asks VNPT SmartCA its status once. With the signature, the CMS fills the prepared field, and the signed PDF is verified and stored as every signing is, which issues a test report. `REJECTED` is a refusal, as below. `EXPIRED`, a transaction still waiting after its expiry, or a signature the certificate does not verify is an outage: the item is queued on `digital_signing.sign`, which sends a new request. Until its expiry, a check that cannot reach VNPT SmartCA leaves the transaction waiting. A finished, refused or expired transaction is deleted.
- A transaction that no longer covers the document's unsigned PDF, or whose document no longer waits for its digital signature, is deleted without being finished.
- The phone checks the transaction when the holder comes back from the app, and each run of `digital_signing.sign` checks every waiting transaction first, so a document is finished, refused or retried when the phone never comes back.
- **Retry Digital Signing** checks a waiting transaction once too: a confirmed one is finished, a refused one tells the person, and an expired one is sent again at once. While it still waits, retrying and printing tell the person the holder has not confirmed it yet.
- A check locks the transaction's row and answers that it still waits when another check holds it, so two checks never sign or issue a document twice.
- The client id of the integration account is not a secret: the phone receives it with `tran_code` to open the transaction in the app. Nothing else from the environment is sent to the phone.

### Signing a PDF

- Signing takes the document version's unsigned PDF, adds an invisible PAdES signature field with Odoo's `odoo.tools.pdf.signature`, and sends the SHA-256 of the CMS signed attributes to VNPT SmartCA. The RSA signature it returns, with the certificate chain, makes the CMS that fills the field. A document type may render this source at signing; test reports supply the PDF prepared and reviewed before approval with their signatures stamped on it, as specified in [Test reports](test-reports.md#report-signatures).
- The signed PDF is checked before it is stored: a signature the certificate does not verify counts as a signing VNPT SmartCA did not confirm, and is retried like an outage.
- The signed file is stored as an attachment of the document, with a `medilab.digital.signature`: the document and its version, the certificate, when VNPT SmartCA signed and the SHA-256 of the file. A document version is signed once; the record is never edited or deleted. An `integration` audit entry on the document records the signing, and an `error` entry a signing that failed.
- A document type takes part by inheriting `medilab.digital.signing.mixin`, naming its report in `_digital_signing_report` and saying when its approval chain is complete. Fully signed means that the final approval level has signed; it does not require issuance or a digital signature. Test reports supply their prepared source PDF rather than rendering one again, and completion of their approval chain starts digital signing before issue.

### Printing

- Printing the report a document type named returns, for a fully signed document, its stored signed PDF, and signs it first when there is none yet. A document still under approval prints the report with its draft mark. An issued test report always returns its stored issued PDF; printing never rewrites it. Fully signed documents are printed one at a time, because merging PDFs breaks their signatures.
- Digital signing is off until an administrator turns it on in the Laboratory settings. While it is off, a fully signed document prints without a digital signature and without the draft mark. A test report issued while it is off keeps that stored PDF after the setting changes.
- A signed PDF prints the address of the verification page.
- On demo data every printed PDF but a label carries the demo watermark, BẢN DEMO – KHÔNG CÓ GIÁ TRỊ PHÁP LÝ over DEMO COPY – NO LEGAL VALIDITY, across each page. The company's **Demo Watermark** turns it on; only `sol_demo` sets it, so a laboratory's own database never has it. It is stamped on each PDF a report renders and each document ONLYOFFICE converts, before the PDF is stored, its signatures stamped or it is digitally signed; a page already stamped and a digitally signed PDF are never stamped again. Sample and container labels are left out, as the watermark would cover their codes.

### Outage and retry

- When digital signing is on and a document becomes fully signed, its PDF is digitally signed at once. When VNPT SmartCA fails, the approval stands, the item `<model>:<id>:<version>` is queued on `digital_signing.sign` and the user is told on the screen. The job retries the item with a growing delay, up to 8 attempts; an item that fails for good alerts the administrator as every failed job item does.
- A signing the certificate holder refused is not retried by the job, which would send them a new request in the app: when approving, retrying or printing meets a refusal, the item is marked failed at once, which alerts the administrator, and the user is told the holder refused it in the VNPT SmartCA app; the job marks an item it tries failed at once in the same way. The document stays pending until a person tries again.
- A document whose signing waits in the queue, or gave up, shows that it is pending, with a button to try again now. Printing it also tries again and, when VNPT SmartCA still fails, tells the user; the queued item stays. A document fully signed before digital signing was turned on is signed the first time it is printed, except an already issued test report whose stored PDF stays unchanged.

### Test reports

- Approval and signing bind the prepared PDF and its DOCX, template and business-data versions. Digital signing and every retry use that same source; a template update or later editor save cannot change it. A marked draft preview is a separate copy and never replaces the prepared source.
- With digital signing on, completing the approval chain stamps the report's signatures on the prepared PDF and signs that stamped PDF. Only after VNPT SmartCA succeeds and the verified signed PDF is stored is the report issued. Until then the approvals stand, the report remains unissued and pending digital signing, and it cannot be delivered or downloaded by the customer. Failure does not mark a previous report replaced or notify the customer of a release.
- With digital signing off, completing the approval chain stores the stamped PDF without a digital signature, then issues the report. A report still pending digital signing when it is turned off is issued that way at its next retry.
- A test report waiting for its signed PDF has the status Pending Digital Signing, whether its signing is queued or gave up, and shows **Retry Digital Signing**; a withdrawn approval takes it out of that status.
- Issuance makes the stored PDF available for delivery and customer download and sends the release notification. For a replacement, only issuance marks the previous report replaced. A retry rechecks that the candidate and its approvals still stand; a withdrawn approval or corrected source cannot issue an obsolete candidate.
- Issued PDFs are downloaded and delivered from storage, including while ONLYOFFICE is unavailable. Internal DOCX drafts are not customer downloads.

### Verification

- `/verify` is a public page where a visitor uploads a PDF. It shows three checks: the digital signature verifies with the certificate the file carries, that certificate is one of the laboratory's, and the content is unchanged: the signature covers the whole file and the file is, byte for byte, one the system stored, found by its SHA-256. The file is valid when all three pass.
- A valid file also shows the document, when it was signed, the certificate with its status and validity as VNPT SmartCA last reported them, and the signatures of the document's approval chain that stand on the signed version: signer, role, level and time.
- Every test report has its own address, `/verify/<token>`, where the token is a random value of at least 128 bits kept on the report and never derived from its number. The report's PDF prints the address as a QR code, with digital signing on or off. The address is on the system's public address, `MEDILAB_PUBLIC_URL` in the environment, so it is the same whether a request or a job prints the PDF; without the variable it is on `web.base.url`, which Odoo keeps at `http://localhost:8069` until an administrator signs in. The page needs no sign-in and shows the report's number, issue date and status, the three checks run on the stored issued PDF when it is digitally signed, and the stored PDF to view or download. A report that is not issued yet shows only that it is not issued. A replaced report shows a warning with the replacement's number and still offers its own PDF. An unknown token shows that no report matches and reveals nothing else.
- The address gives the report to whoever holds its printed copy, and to nobody who has only its number. The page offers the stored PDF at `/verify/<token>/pdf`, shown in the browser, or downloaded with `?download=1`; it answers 404 until the report is issued and for an unknown token.
- Signed PDFs carry no timestamp or long-term validation data. A signature records who authorized the document and is responsible for it, so a file signed while its certificate was valid stays valid on `/verify` after the certificate expires; the page shows the certificate as expired. A PDF reader may report such a signature's validity as unknown.

### Document types of this feature

| Document type       | Actions | Scopes |
| ------------------- | ------- | ------ |
| Signing certificate | read    | all    |
| Digital signature   | read    | all    |
| Signing transaction | read    | all    |

Turning digital signing on, the alert days and refreshing the certificates belong to Odoo's settings group, which the administrator role implies.

## Sandbox

CI does not call VNPT SmartCA. A check against it needs the laboratory's integration account on VNPT's test environment and a test subscriber with a certificate:

1. Set the variables, turn digital signing on and refresh the certificates. The laboratory's certificate is listed as valid with its expiry.
2. Complete a test report's approval chain, and confirm the signing in the VNPT SmartCA app unless the subscriber is SmartCA TH. Its prepared PDF is digitally signed and stored before the report is issued, and opens in a PDF reader as signed with the laboratory's certificate.
3. Upload it on `/verify`: it is valid. Change one byte and upload it again: it is not.

Until that run is done, signing against VNPT SmartCA is unverified. Tests with the client mocked cover the same rules.

## Related documents

- [Shared technical features](../functional/shared.md): SH-04, VNPT SmartCA
- [Approval and signing chain](../business/approval-and-signing-chain.md)
- [Scheduled jobs](scheduled-jobs.md)
- [Settings](settings.md)
- [Audit trail](audit-trail.md)
- [Database diagram](../infrastructure/database/laboratory/laboratory.prisma)
- [Test reports](test-reports.md)
