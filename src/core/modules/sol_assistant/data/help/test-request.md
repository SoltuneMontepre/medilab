# What is a test request and how does it move?
Keywords: test request, request code, request status, test request status, phiếu yêu cầu thử nghiệm, yêu cầu thử nghiệm, phiếu yêu cầu, đơn thử nghiệm, mã yêu cầu, trạng thái yêu cầu
A test request (phiếu yêu cầu thử nghiệm) asks the laboratory to test the samples of one customer, each sample with at least one sample test. Its code, such as `YC.26.11.0001`, is numbered again each month and never changes, since the sample labels print it. People also call it yêu cầu thử nghiệm, phiếu yêu cầu or đơn thử nghiệm.

How it moves:

1. **Draft**, then **confirmed**: it is created from an order Sales confirmed, with its expected samples and sample tests, or by staff who may create test requests, and confirmed.
2. **Sample received** when its first sample is received; its samples can be received only once it is confirmed.
3. **Testing** when its first sample test starts.
4. **Awaiting approval** when every remaining test has its result sent for approval; a rejected or withdrawn result takes it back to testing.
5. **Completed** when every result is approved, then **reported** when its test report is issued.
6. **Sent to customer** (delivered) when the delivery of its current report is recorded. A replacement report or a revoked delivery takes it back to reported.

It can be **cancelled** until its tests are done, as a last resort, only by the lab head (who holds the `cancel` permission on test requests). Cancelling is hidden and refused while any sample of the request is being collected: undo the start of the collection, or record it as failed, first. Cancelled tests and cancelled or rejected samples do not count toward its progress. A test request is never deleted.

Source: docs/functional/laboratory_module/overview.md, docs/glossaries.md
