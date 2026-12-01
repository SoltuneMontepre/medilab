# WF-03 Testing assignment and scheduling

Kiểm chứng WF-03 Testing assignment and scheduling theo [phương pháp](readme.md#phương-pháp) của đợt kiểm chứng luồng chính. Luồng được mô tả trong [Business flows](../../functional/business-flows.md#wf-03-testing-assignment-and-scheduling). File này mới có lượt chạy tay main path; bảng đối chiếu từng path với browser test chưa được lập.

## Chạy tay

### Main path

**Lượt @Browser ngày 27-11-2026 · Mẫu nước PTN.26.11.0090 của đơn S00012.** Claude chạy trên demo local cổng 8069, checkout `b9f6259f` của [#705](https://github.com/SoltuneMontepre/medilab/pull/705) (E-commerce 20.0.1.25.0, Laboratory 20.0.1.59.0), viewport 1280 × 800. Tiếp tục từ [bước 10 của WF-02](wf-02-sample-reception.md#main-path): nhiệm vụ 117 "PTN.26.11.0090: Lead (Pb)" đang mở trong hàng đợi Chemistry. **PO xác nhận:** ☐ Chờ duyệt.

| Bước | Tài khoản | Thao tác | Kết quả mong đợi | Kết quả | Ảnh |
| ---: | --- | --- | --- | --- | --- |
| 1 | demo.head_of_department | Mở Tasks, Department Queue, nhóm Chemistry. Bấm Assign Sample ở dòng PTN.26.11.0090, chọn một thử nghiệm viên được phép thử chỉ tiêu, bấm Assign. | Nhiệm vụ rời hàng đợi và thuộc về thử nghiệm viên đó. | **Đạt**. Danh sách Assignee gồm Dang Thi Lan, Hoang Van Minh và Ly Van Hung. Sau khi giao cho Dang Thi Lan, nhiệm vụ rời hàng đợi và chuyển Assigned. | [Hàng đợi](evidence/2026-11-27-browser/WF03-01a-hang-doi-nut-assign-sample.jpg) · [Chọn người](evidence/2026-11-27-browser/WF03-01b-chon-nguoi-duoc-giao.jpg) · [Nút Assign](evidence/2026-11-27-browser/WF03-01c-nut-assign.jpg) · [Sau khi giao](evidence/2026-11-27-browser/WF03-01d-sau-khi-giao.jpg) |
| 2 | demo.tester | Kiểm thông báo được giao việc. Mở Tasks, My Tasks, rồi mở nhiệm vụ. | Thử nghiệm viên được báo; nhiệm vụ có trong My Tasks; form hiện cách thử đã chấp nhận cùng máy và khung giờ đề xuất; thử nghiệm viên không tự duyệt được. | **Đạt một phần**. Nhiệm vụ có trong My Tasks. Form đề xuất TCVN 7602:2007 trên Atomic absorption spectrometer 2, 18:30 đến 19:15 ngày 28-11, và không có nút Approve Booking. Hệ thống có tạo tin "Hoang Van Minh assigned you PTN.26.11.0090: Lead (Pb)." trên nhiệm vụ, nhưng Discuss và biểu tượng tin nhắn trên web của thử nghiệm viên không hiện tin này. | [Đổi tài khoản](evidence/2026-11-27-browser/DOI-TK-06-thu-nghiem-vien.jpg) · [My Tasks](evidence/2026-11-27-browser/WF03-02a-my-tasks.jpg) · [Đề xuất](evidence/2026-11-27-browser/WF03-02b-de-xuat-may-va-gio.jpg) |
| 3 | demo.head_of_department | Mở chỉ tiêu của mẫu và bấm Approve Booking. | Lịch đặt chuyển từ đề xuất sang đã xếp lịch, đúng cách thử đã chấp nhận, trước hạn nội bộ. | **Đạt**. Lịch đặt máy chuyển Scheduled cho Dang Thi Lan trên Atomic absorption spectrometer 2, 18:30 đến 19:15 ngày 28-11, trước hạn 02-12. Một sự kiện lịch được tạo. Chỉ tiêu vẫn ở Assigned. | [Đổi tài khoản và nút Approve](evidence/2026-11-27-browser/WF03-03a-DOI-TK-07-truong-phong-nut-approve.jpg) · [Sau khi duyệt](evidence/2026-11-27-browser/WF03-03b-sau-khi-duyet.jpg) |
| 4 | demo.tester | Mở lại nhiệm vụ, tab Bookings. Kiểm thông báo đã duyệt và lời nhắc. | Thử nghiệm viên thấy lịch đặt, được báo khi trưởng phòng duyệt và nhận lời nhắc trước giờ bắt đầu. | **Đạt một phần**. Tab Bookings hiện lịch Scheduled với hai thao tác Start và Cancel. Hệ thống có tạo tin "PTN.26.11.0090: Lead (Pb) is approved: it starts at 11/28/2026 06:30:00 PM." trên lịch đặt, nhưng Discuss trên web không hiện tin này. Email mời họp của sự kiện lịch ở trạng thái Cancelled. Lời nhắc trước giờ bắt đầu chưa kiểm, vì cần chạy tác vụ nhắc việc. | [Đổi tài khoản và tab Bookings](evidence/2026-11-27-browser/WF03-04a-DOI-TK-08-thu-nghiem-vien-bookings.jpg) · [Discuss](evidence/2026-11-27-browser/WF03-04b-discuss-khong-co-thong-bao.jpg) |

## Phát hiện

Sẽ review cùng product owner; khi đó mỗi phát hiện được xếp loại và thành issue, câu hỏi hoặc quyết định.

1. Khung giờ đề xuất là 18:30 đến 19:15 thứ Bảy 28-11-2026. Cần đối chiếu với giờ làm việc của phòng thí nghiệm trong [Scheduling](../../specs/scheduling.md).
2. Hai thông báo cho thử nghiệm viên (được giao việc, lịch được duyệt) có được tạo, nhưng lượt này không tìm thấy chỗ thử nghiệm viên đọc chúng trên web. Chưa kiểm chuông thông báo của Medilab Mobile.
3. Email mời họp của sự kiện lịch do việc duyệt tạo ra ở trạng thái Cancelled.
4. Trên form chỉ tiêu có câu "No subcontractor tests this parameter with the method the customer accepted". Với Lead (Pb) trên nước đóng chai, cách thử gửi thầu phụ trong demo dùng ISO 17294-2, khác phương pháp khách đã chấp nhận, nên câu này khớp dữ liệu.

## Tài liệu liên quan

- [Kiểm chứng luồng chính](readme.md)
- [WF-02 Sample reception and handover](wf-02-sample-reception.md)
- [Business flows](../../functional/business-flows.md#wf-03-testing-assignment-and-scheduling)
- [WF-03 test plan](../wf-03-test-plan.md)
