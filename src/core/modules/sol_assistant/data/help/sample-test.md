# What is a sample test and how does it move?
Keywords: sample test, sample test status, way of testing, outsourced test, cancel test, chỉ tiêu của mẫu, phép thử, trạng thái chỉ tiêu, cách thử, gửi thầu phụ
A sample test (chỉ tiêu của mẫu) is one way of testing applied to one sample, with its internal due date. The way of testing is set when it is created and decides the parameter; the customer sees only its parameter and method. People also call it a phép thử.

How it moves:

1. **Waiting** in its department's queue as a testing task, once the department has the sample.
2. **Assigned** when the head of department gives it to an authorized tester or an authorized tester claims it; it can go back to waiting in the queue.
3. **Testing** when the test starts, by starting its booking or entering its first result.
4. **Result entered** when its result is entered and sent for approval. A rejected or withdrawn result takes it back to testing, and a rejection opens a new testing task for a retest.
5. **Approved** when the head of department approves its result. The Lab Head can send its result back when reviewing the report.

A test sent to a subcontractor is **outsourced** until its result is entered. The head of department can **cancel** a test that has no approved result, with a reason, such as a parameter that cannot be tested on the sample; a cancelled test is left out of the report. A sample test is never deleted.

Source: docs/functional/laboratory_module/overview.md, docs/glossaries.md
