# Fewer samples arrive than expected
Keywords: fewer samples, missing samples, samples short, handed over short, not all samples, shortfall, actual samples, another collection, Start sample collection, giao nhận mẫu, giao nhan mau, biên bản giao nhận mẫu, bien ban giao nhan mau, chuyến lấy mẫu, chuyen lay mau, nhân viên kinh doanh, nhan vien kinh doanh

## When this applies
The customer hands over fewer physical samples than the expected samples calculated from the methods' sampling requirements. Staff adjust the expected samples to the actual handover on the handover record, for the customer to confirm. At the customer's site, a sample staff do not record was not handed over.

## What MediLab does by itself
- The part that came is received and tested.
- The sample warns how many expected samples are still missing, the test request's samples show it, and the lists of test requests and samples filter the samples short.
- The next handover record of the request lists the sample, even once received, expecting only the samples still missing, until they are handed over.
- At the end of a collection trip, **Samples arrived** puts the trip's samples that no signed record lists back to expected, to wait for another collection.

## Ways out
1. **Start another collection.** Who: Sales. Consequence: it opens a draft handover record without changing the sample's status; handing the missing samples over clears the shortfall. Needs first: the order has no other open collection task.
2. **Cancel a test that cannot be done.** MediLab does not let Sales cancel the missing part of a sample yet. Who: the head of the testing department, or the Lab Head. Consequence: the test is cancelled with its reason; the part that came stays received and is tested. Needs first: a reason.

## Not allowed
- Starting a collection while the order's collection task is open is refused.
- Nobody types an amount or a unit; staff enter the number of physical samples and choose their packaging.

## Who decides
Sales starts another collection. A test that cannot be done for want of sample is cancelled by the head of its testing department or the Lab Head.

Source: docs/functional/business-flows.md §WF-02-E3; docs/functional/laboratory_module/features/sample-delivery-staff.md §1. Collecting samples
