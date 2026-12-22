# Testing and results

- **Sample test** (chỉ tiêu của mẫu): one way of testing applied to one sample, with its internal due date. Statuses: waiting, assigned, testing, result entered, approved; or outsourced (sent to a subcontractor), or cancelled.
- **Result** (kết quả thử nghiệm): one measurement of a sample test, with its unit and LOD/LOQ copied when created. A way of testing gives numbers or descriptions; a number's result kind is a measured value, below the LOQ or not detected, suggested from the LOD and LOQ, and the system writes its printed text, such as "< 3 mg/L" or "KPH (LOD = 1 mg/L)". Entered, sent and signed for approval by the tester, approved or rejected by the head of department. A retest adds a new result; rejected and interrupted results stay on record. Results are never deleted.

## Flow

1. When a department scans a sample's label, each of its tests there becomes a testing task in the department's queue. The head of department assigns it to an authorized tester, or an authorized tester claims it.
2. The tester runs the booking, saves any files in the sample's folder, enters the result, assesses requested regulation comparisons, then sends and signs it for approval, which finishes the testing task.
3. Sending the result gives the head of department a result approval task (phê duyệt kết quả). The head approves the result or rejects it with a reason, which opens a new testing task for a retest. A test that cannot be done is cancelled by the head with a reason.
4. A machine breakdown or lost calibration during a booking ends it and keeps the recorded data as an interrupted result. The head assesses it as usable, needing a retest or needing more sample. A retest is a new result with a new booking.

Medilab Sync keeps the laboratory's files in step with the laboratory's computers, including each sample's folder.

## Words people use

- **Kết quả**, **kết quả thử nghiệm** and **kết quả kiểm nghiệm** all mean a result; a test report is a phiếu kết quả.
- **Chỉ tiêu của mẫu** and **phép thử** both mean a sample test.
- **Retest** (thử lại): a new result of the same sample test after a rejected or interrupted one.
- **Result kind** (loại kết quả): **Số đo** (measured value), **Dưới ngưỡng định lượng** (below LOQ), **Không phát hiện** (not detected), printed **KPH**, or ND in English, and **Mô tả** (descriptive).
- **Interrupted result**: the data a booking recorded before a fault ended it.
- **Result approval** (phê duyệt kết quả): the task of a result sent for approval, held by the head of the department that tested it until the result is approved or rejected.
- **Testing statistics** (thống kê thử nghiệm): the measures of a period by department and person: completed sample tests, the share completed on time, receipt-to-approval time, overdue sample tests, retests and booked workload.
