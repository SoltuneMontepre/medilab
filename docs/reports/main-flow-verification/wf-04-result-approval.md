# WF-04 Result entry and approval

Kiểm chứng WF-04 Result entry and approval theo [phương pháp](readme.md#phương-pháp) của đợt kiểm chứng luồng chính. Luồng được mô tả trong [Business flows](../../functional/business-flows.md#wf-04-result-entry-and-approval). File này mới có lượt chạy tay main path; bảng đối chiếu từng path với browser test chưa được lập.

## Chạy tay

### Main path

**Lượt @Browser ngày 28-11-2026 · Mẫu nước PTN.26.11.0090 của đơn S00012.** Claude chạy trên demo local cổng 8069, checkout `b9f6259f` của [#705](https://github.com/SoltuneMontepre/medilab/pull/705) (E-commerce 20.0.1.25.0, Laboratory 20.0.1.59.0), viewport 1280 × 800. Tiếp tục từ [bước 4 của WF-03](wf-03-testing-scheduling.md#main-path): lịch đặt máy đã Scheduled cho Dang Thi Lan. Phép thử này không sinh tệp, nên phần lưu tệp vào thư mục của mẫu, Medilab Sync và ký phiên bản tệp không được chạy. Mẫu không có quy chuẩn so sánh. **PO xác nhận:** ☐ Chờ duyệt.

| Bước | Tài khoản | Thao tác | Kết quả mong đợi | Kết quả | Ảnh |
| ---: | --- | --- | --- | --- | --- |
| 1 | demo.tester | Mở nhiệm vụ PTN.26.11.0090: Lead (Pb), tab Lịch đặt máy, bấm Bắt đầu. | Chỉ tiêu chuyển sang đang thử nghiệm, lịch đặt đang thực hiện, máy bận. | **Đạt**. Chỉ tiêu chuyển Đang thử nghiệm, lịch đặt chuyển Đang thực hiện. Máy Atomic absorption spectrometer 2 ở trạng thái in_use. | [Đổi tài khoản và nút Bắt đầu](evidence/2026-11-28-browser/WF04-01a-DOI-TK-01-thu-nghiem-vien-nut-bat-dau.jpg) · [Đang thử nghiệm](evidence/2026-11-28-browser/WF04-01b-dang-thu-nghiem.jpg) |
| 2 | demo.tester | Bấm Nhập kết quả, nhập 0,018, bấm Lưu, rồi bấm Gửi duyệt. | Form giữ đơn vị và LOD/LOQ của cách thử; kết quả được ký và gửi cho trưởng phòng, trưởng phòng được báo; nhiệm vụ thử nghiệm hoàn thành và máy trở lại sẵn sàng. | **Đạt một phần**. Form có đơn vị mg/L, LOD 0,005, LOQ 0,015, máy và giờ bắt đầu của lịch đặt. Khi nhập 0,018, form cảnh báo giá trị lệch quá 3 độ lệch chuẩn so với trung bình 0,004 mg/L của 11 kết quả đã duyệt, và vẫn cho gửi. Sau Gửi duyệt: kết quả Chờ duyệt, nhiệm vụ 117 Done, lịch đặt Done, mẫu Awaiting approval, có tin "Kết quả … đã được gửi duyệt". Gửi duyệt không hỏi xác nhận. Máy vẫn ở in_use dù không còn lịch đặt nào đang thực hiện trên máy. | [Form kết quả](evidence/2026-11-28-browser/WF04-02a-form-ket-qua.jpg) · [Giá trị, cảnh báo và nút Lưu](evidence/2026-11-28-browser/WF04-02b-gia-tri-va-canh-bao-nut-luu.jpg) · [Nút Gửi duyệt](evidence/2026-11-28-browser/WF04-02c-nut-gui-duyet.jpg) · [Chờ duyệt](evidence/2026-11-28-browser/WF04-02d-cho-duyet.jpg) |
| 3 | demo.head_of_department | Mở kết quả và bấm Approve. | Kết quả và chỉ tiêu được duyệt; mẫu hoàn thành khi mọi chỉ tiêu còn lại đã duyệt. | **Đạt**. Kết quả và chỉ tiêu chuyển Approved, cảnh báo đi kèm vẫn hiện cho trưởng phòng. Mẫu nước PTN.26.11.0090 chuyển Completed. Yêu cầu YC.26.11.0051 ở Testing vì mẫu bắp cải chưa thử. | [Đổi tài khoản và nút Approve](evidence/2026-11-28-browser/WF04-03a-DOI-TK-02-truong-phong-nut-approve.jpg) · [Đã duyệt](evidence/2026-11-28-browser/WF04-03b-da-duyet.jpg) |

## Phát hiện

Sẽ review cùng product owner; khi đó mỗi phát hiện được xếp loại và thành issue, câu hỏi hoặc quyết định.

1. Sau khi gửi kết quả, máy Atomic absorption spectrometer 2 vẫn ở in_use, trong khi luồng yêu cầu máy trở lại sẵn sàng. Lượt này không ghi trạng thái của máy trước khi bấm Bắt đầu, nên chưa biết máy đã ở in_use từ demo data hay do lượt chạy.
2. Gửi duyệt ký và gửi kết quả ngay, không có bước xác nhận. Cần đối chiếu với SH-04 trong [Shared technical features](../../functional/shared.md).
3. Nhật ký hoạt động của chỉ tiêu ghi "Notice not delivered: Hoang Van Minh has no portal account and no usable email address" từ tác vụ định kỳ.
4. Giao diện của demo.tester hôm nay là tiếng Việt, hôm 27-11 là tiếng Anh.

## Tài liệu liên quan

- [Kiểm chứng luồng chính](readme.md)
- [WF-03 Testing assignment and scheduling](wf-03-testing-scheduling.md)
- [Business flows](../../functional/business-flows.md#wf-04-result-entry-and-approval)
