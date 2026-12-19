# How are subcontractor results entered?
Keywords: subcontractor results, outsourced test, dispatch, portal, Confirm Receipt, lab QA, enter results, rejected result, kết quả thầu phụ, thầu phụ, phiếu gửi thầu phụ, chỉ tiêu gửi thầu phụ, cổng thông tin
The results of an outsourced sample test are entered either by the subcontractor in its portal or by a lab QA (tester) of the laboratory when the subcontractor does not enter them itself. Each result records who entered it.

**In the subcontractor portal:**

1. From **Dispatches** or the portal home, open a dispatch under **Awaiting receipt** and press **Confirm Receipt**. The dispatch is marked received and the head of department is notified.
2. Open the dispatch's page and enter the results of its sample tests. Results cannot be entered before the dispatch is received, nor for a test cancelled after the dispatch was sent.
3. Each result goes to the head of department for approval as soon as it is entered, and an **Approve outsourced result** task waits in that department's queue until the result is approved or rejected; open the task to decide it. The approving head is: the head of the department testing the sample test or, for a test sent before a department received its sample, of the department of the way the customer accepted, else of the default in-house way, else of the way the Lab Head routed it to. With none of them, the Lab Head approves it.

The portal home counts all, awaiting receipt, results due and overdue dispatches, and lists **Rejected results to enter again**. A rejected result stays on the dispatch page with the head's reason, beside the field to enter the new result. Subcontractors see samples by lab code, sample type and parameters only, never the customer.

**By a lab QA:** once the dispatch is received, a lab QA may enter the result. While a result the subcontractor entered waits for approval, a lab QA cannot enter another one for the test.

An outsourced result has no booking; it belongs to its sample test.

Source: docs/functional/laboratory_module/features/subcontractor.md, docs/functional/laboratory_module/features/tester.md
