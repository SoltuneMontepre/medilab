# What happens while an expired accreditation certificate is being renewed?
Keywords: renewal pending, certificate expired, accreditation lapse, renewal, risk assessment, quality assurance, held for accreditation, report held, gia hạn, chứng nhận hết hạn, gián đoạn công nhận, đánh giá rủi ro, đảm bảo chất lượng, phiếu kết quả bị giữ, VILAS
When an accreditation certificate's last valid day has passed and its renewal is under way, the administrator opens the certificate and presses **Mark Renewal Pending**; its status badge then reads **Renewal Pending** instead of **Expired**. Without it, the expiry locks the open tests the certificate covered. **Clear Renewal Pending** removes the mark.

While the certificate is Renewal Pending:

- An open in-house test that only this certificate covers is not locked: it is planned, booked and tested as usual. It is not accredited, and its sample test, task, booking and result show **Accreditation lapsed: renewal pending** with the certificate's number.
- A result entered then records the lapsed certificate. A report with such a result is held for accreditation: it is signed and issued as usual, but its delivery cannot start, the customer's portal does not offer it and the customer is not told it is ready. The report list shows its delivery as **Held for Accreditation**.

To release the reports, quality assurance records a risk assessment under **Master Data › Legal Records Catalog › Accreditation Risk Assessments**:

1. Choose the lapsed certificate and the renewed certificate, and describe how the lapse affects the results entered during it. The assessment lists the reports it holds.
2. A person whose role may approve risk assessments presses **Approve**. Approval is refused until the renewed certificate is active and valid that day.

Approving releases the held reports that nothing else holds, such as an unpaid order, and tells the customer each issued one is ready. It also clears Renewal Pending, so open tests the renewed certificate does not cover are locked from then. An approved assessment cannot be changed. The released reports keep the accreditation mark their tests had when approved.

Source: docs/functional/laboratory_module/features/lab-head.md, docs/functional/laboratory_module/features/admin.md
