# Catalog

The catalog is the master data the administrator keeps in the Master Data app: what can be tested, how, and against which limits.

- **Test parameter** (chỉ tiêu, code such as `CT.0001`): one property tested on a sample; customers order by parameter, each with its own price. Parameters belong to parameter groups (nhóm chỉ tiêu, `NCT.0001`), which only filter the catalog.
- **Sample type** (loại mẫu, also nền mẫu, `LM.0001`): the material of a sample, in a tree.
- **Testing method** (phương pháp thử): the procedure followed, with its steps.
- **Way of testing** (cách thử): one parameter tested by one method and a performing party, in-house or a subcontractor. It gives the result unit, LOD and LOQ per sample type and its standard turnaround in working days.
- **Regulation** (quy chuẩn, such as QCVN): comparison limits per parameter and sample type.
- **Service package** (gói dịch vụ): the parameters one regulation limits, ordered together at the sum of their prices.
- **Customer** (khách hàng, `KH.0001`): a company or an individual.

## Words people use

- **Chỉ tiêu** is a test parameter; **chỉ tiêu của mẫu** is one parameter of one sample, a sample test.
- **Nền mẫu** and **loại mẫu** both mean the sample type.
- **Cách thử** is the way of testing; **phương pháp thử** the method it follows.
- **LOD** and **LOQ** are the limits of detection and of quantitation, given per sample type by the way of testing and copied onto each result.
- **Quy chuẩn** (regulation) gives limits only to compare with; a test report gives measured results whether or not a comparison was asked for.
