# WF-05 Outsourced testing

Kiểm chứng WF-05 Outsourced testing theo [phương pháp](readme.md#phương-pháp) của đợt kiểm chứng luồng chính. Luồng được mô tả trong [Business flows](../../functional/business-flows.md#wf-05-outsourced-testing). File này mới có lượt chạy tay main path; bảng đối chiếu từng path với browser test chưa được lập.

## Chạy tay

### Main path

**Lượt @Browser ngày 28-11-2026 · Mẫu bắp cải PTN.26.11.0091 của đơn S00012 · Dừng trước bước 4, đi tiếp bằng nhánh A2.** Claude chạy trên demo local cổng 8069, checkout `b9f6259f` của [#705](https://github.com/SoltuneMontepre/medilab/pull/705) (E-commerce 20.0.1.25.0, Laboratory 20.0.1.59.0), viewport 1280 × 800. Tiếp tục từ [bước 10 của WF-02](wf-02-sample-reception.md#main-path): nhiệm vụ 118 "PTN.26.11.0091: Chlorpyrifos" đang mở trong hàng đợi Chemistry. **PO xác nhận:** ☐ Chờ duyệt.

| Bước | Tài khoản | Thao tác | Kết quả mong đợi | Kết quả | Ảnh |
| ---: | --- | --- | --- | --- | --- |
| 1 | demo.head_of_department | Mở Laboratory, Schedule, Outsourcing Suggestions. Bấm Outsource ở dòng PTN.26.11.0091 và xác nhận cách thử gửi thầu phụ. | Hệ thống đề xuất một cách thử gửi thầu phụ có cùng chỉ tiêu và phương pháp; chỉ tiêu chuyển Outsourced và vào một phiếu gửi nháp. | **Đạt**. Đề xuất là Chlorpyrifos – EN 15662:2018 (Southern Microbiology Centre), cùng phương pháp với cách thử khách đã chấp nhận. Sau khi xác nhận, chỉ tiêu chuyển Outsourced và vào phiếu gửi PGTP.2026.0007 ở Draft. Nhiệm vụ thử nghiệm 118 và lịch đặt máy đề xuất của chỉ tiêu chuyển Cancelled. | [Đổi tài khoản và danh sách đề xuất](evidence/2026-11-28-browser/WF05-01a-DOI-TK-03-truong-phong-de-xuat-gui-thau-phu.jpg) · [Nút Outsource](evidence/2026-11-28-browser/WF05-01b-nut-outsource.jpg) · [Cách thử](evidence/2026-11-28-browser/WF05-01c-hop-thoai-cach-thu.jpg) · [Phiếu gửi Draft](evidence/2026-11-28-browser/WF05-01d-phieu-gui-Draft.jpg) |
| 2 | demo.head_of_department | Trên phiếu gửi, chọn nhân viên giao nhận mẫu mang phiếu rồi lưu. | Phiếu gửi nháp có người mang. | **Đạt**. Danh sách chỉ có Vo Van Tai. Phiếu lưu với Sample Delivery Staff là Vo Van Tai. | [Người mang và nút Save](evidence/2026-11-28-browser/WF05-02a-chon-nguoi-mang-nut-save.jpg) |
| 3 | demo.sample_delivery_staff | Mở Schedule, Dispatches to Carry, mở phiếu và bấm Hand Over, để trống dịch vụ vận chuyển. | Phiếu chuyển Sent, ghi ngày gửi, người mang và ngày dự kiến bằng ngày gửi cộng thời gian trả kết quả của cách thử. | **Đạt**. Phiếu chuyển Sent, ngày gửi 28-11, ngày dự kiến 01-12 (cách thử có thời gian trả kết quả 3 ngày), người mang Vo Van Tai. | [Đổi tài khoản và danh sách](evidence/2026-11-28-browser/WF05-03a-DOI-TK-04-giao-nhan-dispatches-to-carry.jpg) · [Nút Hand Over](evidence/2026-11-28-browser/WF05-03b-nut-hand-over.jpg) · [Hộp thoại](evidence/2026-11-28-browser/WF05-03c-hop-thoai-hand-over.jpg) · [Phiếu Sent](evidence/2026-11-28-browser/WF05-03d-phieu-Sent.jpg) |
| 4 | Thầu phụ, trên portal | Xác nhận đã nhận mẫu và nhập kết quả. | Phiếu chuyển Received; kết quả được nhập; trưởng phòng được báo. | **Bị chặn**. Southern Microbiology Centre không có tài khoản portal trong demo data: người liên hệ Le Thi Hoa không có user. Tài khoản demo.subcontractor thuộc Northern Testing Laboratory. | |
| 5 | demo.head_of_department | Duyệt kết quả của thầu phụ. | Chỉ tiêu được duyệt; mẫu hoàn thành và sang WF-06. | Chạy trong [nhánh A2](#wf-05-a2-phòng-thí-nghiệm-nhập-kết-quả-thầu-phụ-gửi-về), bước 3. | |

### WF-05-A2 Phòng thí nghiệm nhập kết quả thầu phụ gửi về

**Lượt @Browser ngày 28-11-2026 · Tiếp tục phiếu PGTP.2026.0007 từ bước 3 của main path.** Product owner chọn nhánh này vì bước 4 của main path bị chặn. Cùng môi trường với lượt main path. **PO xác nhận:** ☐ Chờ duyệt.

| Bước | Tài khoản | Thao tác | Kết quả mong đợi | Kết quả | Ảnh |
| ---: | --- | --- | --- | --- | --- |
| 1 | demo.head_of_department | Mở phiếu gửi PGTP.2026.0007 và bấm Mark Received. | Với thầu phụ không dùng portal, trưởng phòng đánh dấu phiếu đã nhận. | **Đạt**. Phiếu chuyển Received, ngày nhận 28-11. Chỉ tiêu vẫn Outsourced. | [Đổi tài khoản và nút Mark Received](evidence/2026-11-28-browser/WF05-A2-01a-DOI-TK-05-truong-phong-nut-mark-received.jpg) · [Phiếu Received](evidence/2026-11-28-browser/WF05-A2-01b-phieu-Received.jpg) |
| 2 | demo.tester | Mở chỉ tiêu Chlorpyrifos của PTN.26.11.0091, bấm Nhập kết quả, nhập 4,2, bấm Lưu rồi Gửi duyệt. | Người của phòng thí nghiệm nhập kết quả thầu phụ gửi về và gửi cho trưởng phòng duyệt. | **Đạt**. Form giữ đơn vị µg/kg, LOD 1,0, LOQ 3,0 và thầu phụ Southern Microbiology Centre; không có máy. Chỉ tiêu không được đánh dấu công nhận. Sau Gửi duyệt, kết quả ở Chờ duyệt, người nhập là Dang Thi Lan. | [Đổi tài khoản và nút Nhập kết quả](evidence/2026-11-28-browser/WF05-A2-02a-DOI-TK-06-thu-nghiem-vien-nut-nhap-ket-qua.jpg) · [Giá trị và nút Lưu](evidence/2026-11-28-browser/WF05-A2-02b-gia-tri-nut-luu.jpg) · [Nút Gửi duyệt](evidence/2026-11-28-browser/WF05-A2-02c-nut-gui-duyet.jpg) |
| 3 | demo.head_of_department | Mở kết quả và bấm Approve. | Kết quả thầu phụ được duyệt như mọi kết quả khác; khi mọi chỉ tiêu còn lại của mẫu đã duyệt thì mẫu hoàn thành và sang WF-06. | **Đạt**. Kết quả và chỉ tiêu chuyển Approved. Mẫu bắp cải PTN.26.11.0091 chuyển Completed. Cả hai mẫu đã Completed nên YC.26.11.0051 chuyển Completed, và một phiếu kết quả nháp được tạo cho yêu cầu. | [Đổi tài khoản và nút Approve](evidence/2026-11-28-browser/WF05-A2-03a-DOI-TK-07-truong-phong-nut-approve.jpg) · [Đã duyệt](evidence/2026-11-28-browser/WF05-A2-03b-da-duyet.jpg) |

## Phát hiện

Sẽ review cùng product owner; khi đó mỗi phát hiện được xếp loại và thành issue, câu hỏi hoặc quyết định.

1. Demo data không có tài khoản portal cho Southern Microbiology Centre, là thầu phụ duy nhất của Chlorpyrifos trên bắp cải, nên main path không chạy được trên portal với mẫu này.

## Tài liệu liên quan

- [Kiểm chứng luồng chính](readme.md)
- [WF-02 Sample reception and handover](wf-02-sample-reception.md)
- [Business flows](../../functional/business-flows.md#wf-05-outsourced-testing)
