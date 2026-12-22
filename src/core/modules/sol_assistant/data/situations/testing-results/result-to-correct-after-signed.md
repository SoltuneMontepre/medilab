# A result must be corrected after the head approved it
Keywords: correct an approved result, correction, change request, mistake in a result, new version, replaced version, yêu cầu thay đổi, yeu cau thay doi, kết quả thử nghiệm, ket qua thu nghiem, phiên bản mới, phien ban moi, phiếu kết quả, phieu ket qua

## When this applies
Someone finds a mistake in a result whose process is completed: the head of department approved it. A result awaiting approval is retracted instead, and a rejected one is retested.

## What MediLab does by itself
The approved result stays read-only for everyone. When a correction is raised on a result included in an issued report, MediLab creates or links that report's change request by itself, reusing an open one.

## Ways out
1. **Raise a change request.** State what to change and why, and choose who corrects the result among the people of the department testing it who are authorized to test its parameter, by default the tester who held its last testing task. Who: a tester or head who can edit results. Consequence: once the change-request chain approves it, a new unsigned version of the result replaces the old one, which stays readable and is marked replaced; the testing task of the new version is assigned to the chosen corrector, or waits in the department's queue without one, the new version is signed again, and the requester is told of the decision. A report waiting for signature first stops its signing and returns to draft, and gets a fresh signing task once every corrected result is approved; an issued report stays current until the Lab Head signs and issues its replacement. Needs first: no other open change request on that version.

## Not allowed
- A change request without what to change or why.
- Withdrawing an approval once the result's process is completed; the one exception is the Lab Head's rejection of an unissued report naming the result.
- Changing a signed result on any screen.

## Who decides
The change-request chain of results: the head of department. The Lab Head approves the linked report change request. Approval or rejection is final; a rejected request leaves the result unchanged with its reason kept, and a rejected correction is corrected by another change request.

Source: docs/functional/business-flows.md §SF-03; docs/functional/laboratory_module/features/tester.md §4. Corrections; docs/functional/laboratory_module/overview.md §Results; docs/functional/laboratory_module/overview.md §Reports and change requests; docs/functional/shared.md §SH-07; docs/business/approval-and-signing-chain.md
