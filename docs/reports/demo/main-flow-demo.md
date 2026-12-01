# Kịch bản demo luồng chính

Kịch bản trình diễn một đơn hàng đi hết luồng chính, từ báo giá đến khách quét mã QR trên phiếu kết quả. Nhân viên giao nhận mẫu làm mọi việc trên điện thoại và chỉ dùng web để in tem. Buổi demo cho thấy đủ các biểu mẫu, ứng dụng Medilab Mobile và ONLYOFFICE.

## Điều kiện trước buổi demo

| Hạng mục | Yêu cầu |
| --- | --- |
| Môi trường | Production, dữ liệu demo, đã phát hành các issue 813 đến 822 |
| Thanh toán | PayOS bật, khách trả tạm ứng 100% |
| Điện thoại | Pixel 5, cài bản phát hành của Medilab Mobile trỏ về production, đã cấp quyền camera và thông báo, chiếu màn hình qua USB |
| Máy tính | Trình duyệt 1280 × 800, nối máy in tem 50 × 30 mm |
| ONLYOFFICE | Bật, mẫu phiếu kết quả song ngữ có ô `verification_qr` |
| Ký số | Mỗi người ký có ứng dụng xác thực với mã ký của mình |

## Vai và tài khoản

| Vai | Tài khoản demo | Thiết bị |
| --- | --- | --- |
| Quản trị viên | `demo.administrator` | Web |
| Khách hàng | `demo.customer` | Cổng khách hàng, điện thoại để quét QR |
| Kinh doanh | `demo.sales` | Web |
| Giao nhận mẫu | `demo.sample_delivery_staff` | Mobile, web khi in tem |
| Trưởng bộ phận Hóa | `demo.head_of_department` | Web |
| Thử nghiệm viên Hóa | `demo.tester` | Web |
| Thử nghiệm viên Vi sinh | một thử nghiệm viên của bộ phận Vi sinh trong dữ liệu demo | Web |
| Thầu phụ | `demo.subcontractor` | Cổng thầu phụ |
| Trưởng phòng thí nghiệm | `demo.lab_head` | Web |

## Đơn hàng demo

Khách hàng Công ty TNHH Nước Uống Sạch, lấy mẫu tại địa chỉ khách.

| Mẫu | Tên mẫu của khách | Chỉ tiêu | Bộ phận | Cách giao việc |
| --- | --- | --- | --- | --- |
| 1 | Nước khoáng La Vie 500 mL, lô 2411 | Chì (Pb), SMEWW 3113B | Hóa | Trưởng bộ phận phân công |
| 1 | Nước khoáng La Vie 500 mL, lô 2411 | Coliform | Vi sinh | Thử nghiệm viên tự nhận |
| 2 | Nước tinh khiết Aquafina 500 mL, lô 2412 | Chì (Pb), SMEWW 3120 | Hóa | Gửi thầu phụ Phương Bắc |

Mẫu 1 có chỉ tiêu của hai bộ phận nên được bàn giao hai lần. So sánh theo QCVN 6-1:2010/BYT.

## Các bước

Mỗi bước có một ảnh "trước khi bấm" với khung đỏ quanh nút sắp bấm và một ảnh kết quả. Tên ảnh là `DEMO-<bước>-<a hoặc b>-<mô tả>.jpg`, lưu trong `docs/reports/main-flow-verification/evidence/demo/`. Ảnh web chụp ở 1280 × 800 với tỉ lệ điểm ảnh 2; ảnh điện thoại giữ độ phân giải gốc 1080 × 2340.

### Phần 1. Chuẩn bị và báo giá

| Bước | Vai | Thiết bị | Thao tác | Điều cho khán giả thấy |
| --- | --- | --- | --- | --- |
| 01 | Quản trị viên | Web | Mở mẫu phiếu kết quả song ngữ trong ONLYOFFICE | ONLYOFFICE; biểu mẫu phiếu kết quả với ô số phiếu và ô QR |
| 02 | Khách hàng | Cổng | Chọn hai chỉ tiêu cho nước uống đóng chai, chọn lấy mẫu tại địa chỉ, gửi đơn | Danh mục, mẫu dự kiến và dụng cụ chứa |
| 03 | Kinh doanh | Web | Nhận phụ trách đơn, nhập ngày lấy mẫu, xem Làm được và Kịp hạn | Ngày trả kết quả dự kiến do hệ thống tính |
| 04 | Kinh doanh | Web | Bấm Gửi báo giá, kiểm tra thông tin yêu cầu: bên trên phiếu kết quả, bên trên hóa đơn, yêu cầu của khách | Màn hình kiểm tra trước khi gửi (issue 815) |
| 05 | Kinh doanh | Web | Chọn thanh toán trực tuyến, tạm ứng toàn bộ, xem trước PDF, gửi | Biểu mẫu báo giá |
| 06 | Khách hàng | Cổng | Mở báo giá, thanh toán qua PayOS | Mã QR PayOS; đơn tự xác nhận sau khi tiền về |
| 07 | Kế toán | Web | Mở hóa đơn tạm ứng và biên lai | Biểu mẫu hóa đơn và biên lai |
| 08 | Kinh doanh | Web | Mở yêu cầu thử nghiệm vừa sinh, bấm Bắt đầu lấy mẫu, hẹn giờ | Biểu mẫu yêu cầu thử nghiệm; việc lấy mẫu vào hàng chờ |

### Phần 2. Lấy mẫu trên điện thoại

| Bước | Vai | Thiết bị | Thao tác | Điều cho khán giả thấy |
| --- | --- | --- | --- | --- |
| 09 | Giao nhận mẫu | Mobile | Mở Việc cần làm, nhận việc lấy mẫu | Lịch hẹn, địa điểm, người liên hệ |
| 10 | Giao nhận mẫu | Mobile | Bấm Bắt đầu đi lấy mẫu | Trên web mẫu chuyển Đang đi lấy mẫu tại khách hàng (issue 813) |
| 11 | Giao nhận mẫu | Mobile | Với từng mẫu: nhập trạng thái vật lý, lượng mẫu, tình trạng, chụp ảnh | Camera; ảnh gắn vào mẫu |
| 12 | Khách hàng | Mobile | Xem biên bản giao nhận dạng PDF đến cuối, ký tay trên màn hình | Biểu mẫu biên bản giao nhận; nút Ký chỉ bật khi đã xem hết (issue 814) |
| 13 | Giao nhận mẫu | Mobile | Nhập mã ký, hoàn tất biên bản | Hai chữ ký; e-mail biên bản gửi cho khách |
| 14 | Giao nhận mẫu | Mobile | Về phòng thí nghiệm, bấm Mẫu đã về đến đơn vị, nhập vị trí kho tổng | Trên web mẫu chuyển Đã về đến đơn vị |

### Phần 3. In tem và bàn giao

| Bước | Vai | Thiết bị | Thao tác | Điều cho khán giả thấy |
| --- | --- | --- | --- | --- |
| 15 | Giao nhận mẫu | Web | Mở yêu cầu thử nghiệm, bấm In tem | Biểu mẫu tem: mã PTN, mã yêu cầu, hạn trả, QR, không có tên khách |
| 16 | Giao nhận mẫu | Mobile | Quét tem mẫu 1 và mẫu 2, chọn bộ phận Hóa, xác nhận | Bàn giao tới phòng ban ở trạng thái đang giao (issue 816) |
| 17 | Giao nhận mẫu | Mobile | Quét tem mẫu 1, chọn bộ phận Vi sinh, xác nhận | Mẫu 1 có hai lần bàn giao |
| 18 | Trưởng bộ phận Hóa | Web | Quét tem hoặc nhập mã tem để nhận mẫu | Bàn giao chuyển đã nhận; mẫu chuyển Phòng ban đã nhận |
| 19 | Thử nghiệm viên Vi sinh | Web | Quét tem nhận mẫu 1 | Việc thử nghiệm vào hàng chờ của bộ phận |

### Phần 4. Thử nghiệm

| Bước | Vai | Thiết bị | Thao tác | Điều cho khán giả thấy |
| --- | --- | --- | --- | --- |
| 20 | Trưởng bộ phận Hóa | Web | Phân công chỉ tiêu Chì của mẫu 1 cho thử nghiệm viên, duyệt lịch máy | Trưởng bộ phận phân việc; lịch máy |
| 21 | Thử nghiệm viên Vi sinh | Web | Bấm Nhận việc trên Coliform của mẫu 1 | Thử nghiệm viên tự nhận; việc bị khóa với người khác |
| 22 | Trưởng bộ phận Hóa | Web | Trên chỉ tiêu Chì của mẫu 2 bấm Gửi thầu phụ, chọn cách thử của Phương Bắc, gửi phiếu | Biểu mẫu phiếu gửi thầu phụ |
| 23 | Thử nghiệm viên Hóa | Web | Mở bảng tính kết quả của mẫu 1 trong ONLYOFFICE, sửa một ô, lưu | ONLYOFFICE; phiên bản tệp mới |
| 24 | Thử nghiệm viên Hóa | Web | Nhập kết quả Chì, kết luận theo quy chuẩn, gửi duyệt bằng mã ký | Cảnh báo so với giới hạn; chữ ký |
| 25 | Thử nghiệm viên Vi sinh | Web | Nhập kết quả Coliform, gửi duyệt | Hai bộ phận làm song song |
| 26 | Thầu phụ | Cổng thầu phụ | Nhập kết quả Chì của mẫu 2 | Thầu phụ tự nhập kết quả |
| 27 | Trưởng bộ phận | Web | Duyệt ba kết quả bằng mã ký | Kết quả đã duyệt; phiếu kết quả nháp tự sinh |

### Phần 5. Phiếu kết quả và xác minh

| Bước | Vai | Thiết bị | Thao tác | Điều cho khán giả thấy |
| --- | --- | --- | --- | --- |
| 28 | Trưởng phòng | Web | Mở phiếu chờ ký, xem PDF đã dựng | Biểu mẫu phiếu kết quả: Số/No `00001.2612/KQ-VTT`, Mã số/Code, mã QR (issue 817, 818) |
| 29 | Trưởng phòng | Web | Ký bằng mã ký; phiếu được ký số và phát hành | Trạng thái Đã phát hành |
| 30 | Giao nhận mẫu | Web | Ghi nhận giao phiếu cho khách | E-mail báo kết quả gửi cho khách |
| 31 | Khách hàng | Cổng | Tải phiếu kết quả | Phiếu trên cổng khách hàng |
| 32 | Bất kỳ ai | Điện thoại | Dùng camera quét mã QR trên phiếu | Trang xác minh công khai hiện bản PDF gốc, không cần đăng nhập |

## Biểu mẫu xuất hiện

| Biểu mẫu | Bước |
| --- | --- |
| Mẫu phiếu kết quả trong ONLYOFFICE | 01 |
| Báo giá | 05 |
| Hóa đơn và biên lai | 07 |
| Yêu cầu thử nghiệm | 08 |
| Biên bản giao nhận mẫu | 12 |
| Tem mẫu | 15 |
| Phiếu gửi thầu phụ | 22 |
| Phiếu kết quả | 28 |

## Phương án dự phòng

- PayOS chậm: Kinh doanh đổi sang chuyển khoản, khách báo đã chuyển, Kế toán xác nhận.
- Máy in tem trục trặc: mở PDF tem trên màn hình và nhập mã tem bằng tay ở bước 16 đến 19.
- Điện thoại mất kết nối: mọi nút của chuyến lấy mẫu và bàn giao đều có trên web.

## Tài liệu liên quan

- [Business flows](../../functional/business-flows.md)
- [Sample delivery staff](../../functional/laboratory_module/features/sample-delivery-staff.md)
- [Medilab Mobile](../../functional/laboratory_module/applications/medilab-mobile.md)
- [Lab head](../../functional/laboratory_module/features/lab-head.md)
- [Sales](../../functional/ecommerce_module/features/sales.md)
