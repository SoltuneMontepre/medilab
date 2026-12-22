# What is a test report and how does it move?
Keywords: test report, report number, report status, issued report, replaced report, report delivery, phiếu kết quả, phiếu kết quả thử nghiệm, phiếu trả kết quả, báo cáo kết quả, báo cáo thử nghiệm, số phiếu kết quả
A test report (phiếu kết quả) gives the results of one test request, covering all its samples, and is signed by the Lab Head. Its number, such as `00001.2612/KQ-VTT`, is reserved when its PDF is prepared. Nobody edits it, and a QR code on it opens its public verification page. People also call it phiếu kết quả thử nghiệm, phiếu trả kết quả or báo cáo kết quả.

How it moves:

1. **Draft** when every sample test of the request is approved or cancelled; the Lab Head gets a signing task.
2. The Lab Head reviews the prepared PDF and signs it, or rejects it naming the results to check again; it stays a draft until those results are approved again.
3. **Issued** when the last signature is given and the PDF is stored, which notifies the customer. If digital signing fails, it is **pending signing** until a retry succeeds or the Lab Head issues it with their signing code, without a digital signature.
4. **Sent to customer** (delivered) when its delivery is recorded, by e-mail, in person or by post. The person who recorded a delivery in person or by post can revoke it.
5. **Replaced** when a corrected version, made through a change request, is issued. A replaced report keeps its signed PDF and still lists the results that PDF prints, not the corrected ones. From the approval of the change request until the corrected version is issued, the report's verification page still shows the report and its PDF but warns that it is being corrected under that change request and that a replacement report will be issued.

Source: docs/functional/laboratory_module/overview.md, docs/functional/laboratory_module/features/lab-head.md, docs/glossaries.md
