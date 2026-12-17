# BPMN diagrams

The business processes of service testing as BPMN 2.0 diagrams, compared step by step with MediLab. They form Annex 02 (Phụ lục 02) of the requirement confirmation the company signed on 13-10-2026, which the company's director signs to confirm that the processes are the ones the company advised and that MediLab follows them.

The annex and the text of the diagrams are in Vietnamese, because the company reads and signs them.

## What the annex states

- The company advised the processes. They take over how its quality control department organises testing: sampling, sample receipt, a signed result for each parameter, and a result sheet signed by the analyst and the head of the department.
- These are the processes the company applies to service testing.
- MediLab follows them. A table under each diagram gives, for each business step, who takes it, the MediLab function for it, the item of Annex 01 that requires it and what the step rests on.

A step rests either on the company's result sheet BM3/PQ-HT-002/1, cited with the field of the sheet, or on the company's advice.

## Reading a diagram

- A pool is a party and a lane inside it is a role, named as in the [glossary](../../glossaries.md). A task sits in the lane of whoever does it.
- Only what people do is drawn. What MediLab does by itself is in the table, not in the diagram.
- A thin circle starts a process and a thick circle ends it. An envelope in the circle starts the process when something arrives from another party.
- A diamond with a cross is a decision. Its question is written beside it and each line that leaves it carries its answer.
- A box with a plus sign is a process that has a diagram of its own.
- A solid arrow gives the order of the tasks of one party. A dashed arrow is something handed from one party to another, named on the line.

## Files

- [business-processes.drawio](business-processes.drawio): the legend, the overview and the eight processes, one per page. The pictures are made from it.
- [final](final): the picture of each page, named after the page.
- [build.mjs](build.mjs): the script that writes the pictures.
- [Annex 02 as Word](<Phụ lục 02 - Đối chiếu quy trình nghiệp vụ.docx>): the document to print and sign, with the pictures and the comparison tables.
- [Annex 02 as PDF](<Phụ lục 02 - Đối chiếu quy trình nghiệp vụ.pdf>): the same document. The overview is an A3 landscape page, each process is an A4 landscape page with its table on the next page, and the other pages are A4 portrait.

## Changing a diagram

Open `business-processes.drawio` with draw.io desktop and change it there, then write the pictures from this folder:

```bash
node build.mjs
```

The build needs Node.js and draw.io desktop, whose path `DRAWIO` can give. Then replace the picture in the Word file, change the rows of its comparison table to match, and save the Word file as PDF again.

## Pages

| Page                                                                                                         | Flow                                                    | Roles                                                                                         |
| ------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------- | --------------------------------------------------------------------------------------------- |
| [Chú giải ký hiệu](<final/Chú giải ký hiệu.png>)                                                             | The legend                                              |                                                                                               |
| [Sơ đồ tổng quan](<final/Sơ đồ tổng quan từ đơn hàng đến phiếu kết quả.png>)                                 | The eight processes from order to test report            | All                                                                                           |
| [WF-01 Từ đơn hàng đến yêu cầu thử nghiệm được xác nhận](<final/WF-01 Từ đơn hàng đến yêu cầu thử nghiệm được xác nhận.png>) | WF-01 Order to confirmed test request                   | Khách Hàng, Nhân Viên Kinh Doanh, Trưởng Phòng Kinh Doanh, Kế Toán                            |
| [WF-02 Tiếp nhận và bàn giao mẫu](<final/WF-02 Tiếp nhận và bàn giao mẫu.png>)                               | WF-02 Sample reception and handover                     | Khách Hàng, Nhân Viên Giao Nhận Mẫu, Trưởng Phòng                                             |
| [WF-03 Phân công và xếp lịch thử nghiệm](<final/WF-03 Phân công và xếp lịch thử nghiệm.png>)                 | WF-03 Testing assignment and scheduling                 | Trưởng Phòng, Thử Nghiệm Viên                                                                 |
| [WF-04 Nhập và duyệt kết quả](<final/WF-04 Nhập và duyệt kết quả.png>)                                       | WF-04 Result entry and approval                         | Thử Nghiệm Viên, Trưởng Phòng                                                                 |
| [WF-05 Thử nghiệm thuê ngoài](<final/WF-05 Thử nghiệm thuê ngoài.png>)                                       | WF-05 Outsourced testing                                | Trưởng Phòng, Nhân Viên Giao Nhận Mẫu, Thầu Phụ                                               |
| [WF-06 Ký, phát hành và giao phiếu kết quả](<final/WF-06 Ký, phát hành và giao phiếu kết quả.png>)           | WF-06 Report signing, release and delivery              | Giám Đốc, Trưởng Phòng, Nhân Viên Kinh Doanh, Nhân Viên Giao Nhận Mẫu, Khách Hàng             |
| [SF-01 Lập hóa đơn và thu tiền](<final/SF-01 Lập hóa đơn và thu tiền.png>)                                   | SF-01 Invoicing and payment collection                  | Khách Hàng, Nhân Viên Kinh Doanh, Kế Toán                                                     |
| [SF-03 Yêu cầu sửa chứng từ đã ký](<final/SF-03 Yêu cầu sửa chứng từ đã ký.png>)                             | SF-03 Change request on a signed document               | Thử Nghiệm Viên, Trưởng Phòng, Giám Đốc                                                       |

Each process diagram holds the main path and the branches of its business decisions. The alternative paths and exceptions of a flow are in [Business flows](../../functional/business-flows.md).

## Related documents

- [Business flows](../../functional/business-flows.md)
- [Glossary](../../glossaries.md)
- [Requirement confirmation](../../Giay_Xac_Nhan.pdf)
- [Swimlane diagrams](../swimlane-diagram/readme.md)
- [Activity diagrams](../activity-diagram/readme.md)
- [Reports](../readme.md)
