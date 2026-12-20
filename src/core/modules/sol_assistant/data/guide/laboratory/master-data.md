# Master data

The administrator keeps master data in the Master Data app; quotations, the portal and testing all read it.

- **Test parameter** (chỉ tiêu, `CT.0001`): one property tested on a sample; customers order by parameter. **Parameter groups** (nhóm chỉ tiêu, `NCT.0001`) form a tree that filters the catalog. Each parameter has one main group, one of its groups, which reports per group, such as revenue, count it under.
- **Sample type** (loại mẫu, also nền mẫu, `LM.0001`): the material of a sample, in a tree, with how to store, keep and dispose of it.
- **Packaging type** (loại bao bì): what the physical samples of a sample are handed over in, such as a bottle, a jar or a bag, chosen at collection and at the counter.
- **Testing method** (phương pháp thử) and **testing field** (lĩnh vực thử nghiệm: Sinh, Hóa, Dược): the procedure with its steps and sampling requirements, and the field that classifies it. A method is a **standard** (tiêu chuẩn, such as TCVN, ISO or AOAC) or an **in-house method** (phương pháp nội bộ) that names its **reference standard** (tiêu chuẩn viện dẫn); it links its official text (văn bản gốc) and keeps its PDF. A standard without official text or PDF, or an in-house method without reference standard or PDF, is warned about and found by the Without Official Text filter.
- **Way of testing** (cách thử): one parameter tested by one method, in-house by a department or by a subcontractor, with its standard turnaround and whether its results are numbers or descriptions. On each sample type it applies to, it gives the unit, the LOD and LOQ, and whether it is the default way there. Ways are kept on the parameter's form.
- **Measurement unit** (đơn vị đo): a unit with its category; values convert only within a category.
- **Regulation** (quy chuẩn, such as QCVN) and its **limits** (giới hạn quy chuẩn): the limit per parameter and sample type that results may be compared with. A regulation names its issuing document (văn bản ban hành), links its official text and names the regulation that replaces it; a limit may name its clause (điều khoản), such as Table 1, item 12.
- **Accreditations, registrations and designations** (công nhận, đăng ký và chỉ định): one list of the laboratory's legal records, of a kind: accreditation (ISO 17025, the default), testing activity registration (đăng ký hoạt động thử nghiệm), designation by a ministry (chỉ định của bộ quản lý), environmental monitoring eligibility (đủ điều kiện quan trắc môi trường) or other, each with its scope lines. A record's mark prints after a parameter on the report while it is valid and one of its lines covers the result's method, parameter and sample type. An in-house test that no valid line of an accreditation, a testing activity registration or an environmental monitoring eligibility covers is locked until the Lab Head unlocks it (mở khóa) with a reason; a designation never locks. Regulations, these records and testing methods keep their PDF. While an expired accreditation is marked Renewal Pending (đang gia hạn), its tests go on and their reports are held until quality assurance approves an accreditation risk assessment (đánh giá rủi ro gián đoạn công nhận) naming the renewed certificate.
- **Location** (vị trí): any place in the premises, in a tree, optionally a department's and bookable.
- **Machine** (máy) and its **service records** (lịch sử bảo trì máy): the machine with its status, the methods it runs, and each calibration, maintenance or repair.
- **Chemical** (hóa chất): its identity, storage conditions and the methods that use it.
- **Subcontractor** (thầu phụ, `TP.0001`): an outside laboratory, with its contract, contact and accreditation. Its Parameters tab lists the ways of testing it tests; whoever may create or edit ways of testing adds and changes them there.

Other data the laboratory keeps lives outside the Master Data app:

- **Customer** (khách hàng, `KH.0001`): a company or an individual, under Laboratory › Customers.
- **Report template** (mẫu biểu mẫu): the versioned layout of a printed document, such as the test report, under Laboratory › Configuration › Document Templates.
- **Service package** (gói dịch vụ): the parameters one regulation limits, ordered together, under Sales › Prices.

## Words people use

- **Chỉ tiêu** is a test parameter; **chỉ tiêu của mẫu** is one parameter of one sample, a sample test.
- **Nền mẫu** and **loại mẫu** both mean the sample type.
- **Quy chuẩn** gives limits only to compare with; a report gives measured results either way.
- Test parameters, ways of testing and subcontractors are archived, never deleted.
