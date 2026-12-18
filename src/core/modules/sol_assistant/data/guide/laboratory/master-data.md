# Master data

The administrator keeps master data in the Master Data app; quotations, the portal and testing all read it.

- **Test parameter** (chỉ tiêu, `CT.0001`): one property tested on a sample; customers order by parameter. **Parameter groups** (nhóm chỉ tiêu, `NCT.0001`) form a tree and only filter the catalog.
- **Sample type** (loại mẫu, also nền mẫu, `LM.0001`): the material of a sample, in a tree, with how to store, keep and dispose of it.
- **Testing method** (phương pháp thử) and **testing field** (lĩnh vực thử nghiệm: Sinh, Hóa, Dược): the procedure with its steps and sampling requirements, and the field that classifies it.
- **Measurement unit** (đơn vị đo): a unit with its category; values convert only within a category.
- **Regulation** (quy chuẩn, such as QCVN) and its **limits** (giới hạn quy chuẩn): the limit per parameter and sample type that results may be compared with. A regulation names its issuing document (văn bản ban hành), links its official text and names the regulation that replaces it; a limit may name its clause (điều khoản), such as Table 1, item 12.
- **Quality registration** (hồ sơ đăng ký chất lượng, `HS.0001`): a dossier registered with an authority for parameter and method pairs; its mark prints on the report until it expires.
- **Accreditation certificate** (giấy chứng nhận công nhận): the ISO 17025 certificate and its scope lines. An in-house test no valid scope line covers is locked until the Lab Head unlocks it (mở khóa) with a reason. Regulations, dossiers and certificates keep their PDF. While an expired certificate is marked Renewal Pending (đang gia hạn), its tests go on and their reports are held until quality assurance approves an accreditation risk assessment (đánh giá rủi ro gián đoạn công nhận) naming the renewed certificate.
- **Location** (vị trí): any place in the premises, in a tree, optionally a department's and bookable.
- **Machine** (máy) and its **service records** (lịch sử bảo trì máy): the machine with its status, the methods it runs, and each calibration, maintenance or repair.
- **Chemical** (hóa chất): its identity, storage conditions and the methods that use it.
- **Subcontractor** (thầu phụ, `TP.0001`): an outside laboratory, with its contract, contact and accreditation.
- **Customer** (khách hàng, `KH.0001`): a company or an individual.
- **Report template** (mẫu biểu mẫu): the versioned layout of a printed document, such as the test report.
- **Service package** (gói dịch vụ): the parameters one regulation limits, ordered together.

## Words people use

- **Chỉ tiêu** is a test parameter; **chỉ tiêu của mẫu** is one parameter of one sample, a sample test.
- **Nền mẫu** and **loại mẫu** both mean the sample type.
- **Quy chuẩn** gives limits only to compare with; a report gives measured results either way.
- Test parameters, ways of testing and subcontractors are archived, never deleted.
