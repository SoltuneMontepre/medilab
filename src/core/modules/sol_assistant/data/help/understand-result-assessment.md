# What do LOD, LOQ, the limit, the system assessment and the conclusion mean on a result?
Keywords: LOD, LOQ, limit of detection, limit of quantification, QCVN, regulation limit, acceptance limit, system assessment, conclusion, override, reason, usual range, past results, below LOQ, not detected, needs assessment, giới hạn phát hiện, giới hạn định lượng, quy chuẩn, đánh giá của hệ thống, kết luận
A result keeps these apart:

- **LOD and LOQ** come from the way of testing. They only say whether a value is detected (at or above the LOD) and reliably quantified (at or above the LOQ). They are not the pass or fail range. Below the LOD the Detection line says not detected and the result's kind is suggested as Not detected; below the LOQ it says detected but not quantified and the kind is suggested as Below LOQ, printed as "< 0.05 mg/L" with the copied LOQ and unit.
- **Regulation limit** is the acceptance limit of the sample's regulation (QCVN) for the parameter on the sample's type. The form links the regulation and its clause. It is what a value passes or fails against.
- **System assessment** is calculated and read-only. A numeric value against a numeric limit is pass or fail. A result without a usable limit is insufficient basis. A result below the LOQ, not detected or described, or a value below the LOD or LOQ, is "needs assessment": the system never passes it.
- **Laboratory conclusion** is the tester's decision. It starts as the system assessment. A conclusion that differs from a pass, fail or insufficient-basis assessment needs a reason before the result is sent or approved, and the system assessment stays on the result beside it. Pass to fail and fail to pass are both allowed with a reason. Changing the value of a draft result suggests its kind again, and changing its value or its kind removes the conclusion given before, so the tester concludes again.
- **Comparison with past results** is the usual range of approved results of the way of testing on the sample type. It is only a hint for the tester and never a conclusion.

"On the report" under the conclusion shows the result, its limit and the wording the report prints for the chosen conclusion, such as "Meets QCVN 6-1:2010/BYT" or "Does not meet QCVN 6-1:2010/BYT", so the tester can check it before sending.

Not every method has every limit. An upper limit of quantification, a working range, a reference range and a measurement uncertainty are not recorded on a result yet; this is an open question for the laboratory.

Source: docs/functional/laboratory_module/features/tester.md
