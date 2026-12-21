# Reports and signing

- **Test report** (phiếu kết quả), number such as `00001.2612/KQ-VTT` (five digits, year and month, `/KQ-` and the laboratory's code), reserved when its PDF is prepared: one per test request, covering all its samples. Statuses: draft, signing, pending signing (digital signing failed), issued, sent to customer (delivered), replaced. Nobody edits it; the Lab Head signs it, and a QR code opens its public verification page.
- **Change request** (yêu cầu thay đổi): a request to change a document whose process is completed, such as an approved result or an issued report. Requested, then approved and applied, or rejected. Approval creates a new version; the signed version stays readable.

## Flow

1. When every sample test of a request is approved or cancelled, the system creates the draft report and a signing task for the Lab Head.
2. The Lab Head reviews the prepared PDF and signs it, or rejects it naming the results to check again. With digital signing on, the PDF is signed through VNPT SmartCA before the report is issued; when VNPT SmartCA fails, the Lab Head issues it with their signing code instead, without a digital signature. Issuing notifies the customer.
3. The report is delivered by e-mail, in person (sample delivery staff record who collected it and when) or by post (a posting task for sample delivery staff). A recorded delivery marks the report and its request sent to the customer.

## Signing

Approving is signing: each document type has an approval chain of levels, each signed by a person holding its role. From the first signature a document is read-only. Until its process is completed a signer may withdraw their signature, once every later signature is withdrawn. After that, a change is a change request signed through the change-request chain of the document type, such as the head of department for a result and the Lab Head for a report.

A signature needs the person's signature image and a signing confirmation: a current code of their signing authenticator. A good code opens a confirmation window, 10 minutes by default, in which no code is asked again on the same browser or phone. The Lab Head signing a test report while digital signing is on gives no code: VNPT SmartCA signing the PDF confirms it, and a code is asked only when VNPT SmartCA fails. Only the person sets their own signature.

## Words people use

- **Phiếu kết quả**, **phiếu kết quả thử nghiệm**, **phiếu trả kết quả**, **báo cáo kết quả** and **báo cáo thử nghiệm** all mean the test report. The Reports app holds analyses, not test reports.
- **Duyệt** (approve) and **ký** (sign) are the same act in MediLab; **từ chối** is to reject, with a reason.
- **Yêu cầu thay đổi** and **yêu cầu sửa** both mean a change request.
