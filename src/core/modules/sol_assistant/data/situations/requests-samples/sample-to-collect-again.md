# A sample must be collected again
Keywords: collect again, recollect, request the same sample again, more sample, sample on hold, failed subcontract delivery, chuyến lấy mẫu, chuyen lay mau, nhân viên giao nhận mẫu, nhan vien giao nhan mau, giao nhận mẫu, giao nhan mau, thầu phụ, thau phu

## When this applies
A head of department asks for a sample to be collected again, because it arrived insufficient or because its delivery to a subcontractor failed.

## What MediLab does by itself
- Asking schedules a sample collection task in the shared queue of sample delivery staff, shows the sample it is for and records who asked and when. Sample delivery staff are notified that it waits in their queue.
- The sample waits on hold with its lab code, sample tests and testing tasks.
- A sample received again after a failed subcontract delivery keeps its sample tests and testing tasks and gets no new ones.

## Ways out
1. **Ask for the sample again.** Who: head of department; the Lab Head in any department. Consequence: the collection task is created and the sample waits on hold. Needs first: nothing.
2. **Claim the collection task and collect the sample.** Who: sample delivery staff. Consequence: the collection brings the sample back to received. Needs first: no other open collection of the staff member closer than the travel buffer, 60 minutes by default.
3. **Put its tests in a new dispatch.** For a sample whose delivery to a subcontractor failed. Who: head of department. Consequence: the tests, which stayed outsourced, are dispatched again. Needs first: the same sample is received again.

## Not allowed
- Claiming a collection closer than the travel buffer to another of the staff member's open collections is refused.

## Who decides
The head of department asks; sample delivery staff claim the task from their shared queue.

Source: docs/functional/business-flows.md §WF-02-E1; docs/functional/business-flows.md §WF-02-E5; docs/functional/business-flows.md §WF-05-E3; docs/functional/laboratory_module/features/head-of-department.md §2. Samples and results; docs/functional/laboratory_module/features/head-of-department.md §3. Outsourcing; docs/functional/laboratory_module/features/sample-delivery-staff.md §1. Collecting samples; docs/functional/laboratory_module/features/sample-delivery-staff.md §2. Receiving samples; docs/functional/laboratory_module/features/lab-head.md §5. Work of every department; docs/functional/shared.md §SH-10 Tasks and to-do list
