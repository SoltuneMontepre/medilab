# My result warns that it is unusual before I send it
Keywords: unusual result, sanity check, sanity warning, usual range, close to the limit, above the limit, below the limit, red, yellow, warning before sending, kết quả thử nghiệm, ket qua thu nghiem, giới hạn quy chuẩn, gioi han quy chuan, quy chuẩn, quy chuan

## When this applies
Before a numeric result is sent for approval, it is compared with the approved results of the same parameter, way of testing and sample type, whoever the customer, and with the regulation limit. It warns when there are enough approved results, 10 by default, and the value is more than 3 standard deviations from their mean, or when the value is within 10% of the regulation limit or outside it. A value exactly on the margin warns too. A result below the LOQ, not detected or described is not checked.

## What MediLab does by itself
On the web the result shows its usual range and its regulation limit, and the value is red outside the limit, yellow outside the usual range only and green within the limit. Medilab Mobile shows the reason as a warning. Nothing is sent until the tester sends it.

## Ways out
1. **Check the measurement.** Check the value against the warning before sending it. Who: tester. Consequence: nothing goes for approval meanwhile. Needs first: nothing.
2. **Send it anyway.** Send and sign the result with its warning. Who: tester. Consequence: the reason found when it is sent stays on the result, and the head who approves it sees the warning. Needs first: nothing.

## Not allowed
- Sending a numeric value outside the copied regulation limit, once converted to the result's unit, as a pass.
- A warning naming a customer or showing another customer's sample.

## Who decides
The tester decides whether to send it; the head of department judges the value when approving or rejecting the result.

Source: docs/functional/laboratory_module/features/tester.md §2. Results; docs/functional/laboratory_module/overview.md §Results; docs/functional/business-flows.md §WF-04-E2; docs/functional/laboratory_module/features/head-of-department.md §2. Samples and results
