# WF-02 Sample reception and handover

Kiểm chứng WF-02 Sample reception and handover theo [phương pháp](readme.md#phương-pháp) của đợt kiểm chứng luồng chính. Luồng được mô tả trong [Business flows](../../functional/business-flows.md#wf-02-sample-reception-and-handover). WF-02 sở hữu các tính năng F-15, F-16, F-17 và F-18 của [danh sách tính năng](../feature-list/readme.md).

## Lượt chạy browser test

[`sample-reception.cy.js`](../../../src/tests/cypress/e2e/flows/wf-02-sample-reception/sample-reception.cy.js) đạt 17/17 ca trong lượt chạy Cypress App với Chrome ngày 18-11-2026 tại `418927b1` (nhánh `hoang-test-local`), thời gian 5 phút 5 giây.

Đối chiếu lại spec, setup, code Odoo và BM04 ở `899b6e7d`. Các bảng độ phủ ghi hành vi mà test đang kiểm. Kết quả chạy tay trên demo nằm ở mục Chạy tay bên dưới. Chưa chạy lại Cypress.

## Các path

| Path | Tài liệu | BM04 | Browser test | Kết luận | Chạy tay |
| --- | --- | --- | --- | --- | --- |
| Main | Khách mang mẫu tới; nhân viên giao nhận mẫu chỉnh nhu cầu lấy mẫu dự kiến theo thực tế bàn giao, ghi tình trạng và chênh lệch, lấy chữ ký của khách, in tem và bàn giao mẫu cho các phòng ban. | DS-02a | TC-WF02-M | Partial | [A bị chặn ở đầu luồng. B in được tem trước khi ký.](#main-path) |
| A1 | Nhân viên giao nhận mẫu nhận nhiệm vụ giao nhận mẫu mà kinh doanh đã tạo trên đơn, lấy mẫu tại chỗ khách, chụp ảnh qua giao diện web và lấy chữ ký xác nhận của khách; khả năng đi lấy mẫu tính cả thời gian di chuyển dự phòng, mặc định 60 phút. | F-16 | TC-WF02-A1 | Partial | Không chạy tay |
| A3 | Mẫu do hai phòng ban thử được bàn giao cho cả hai, mỗi phòng ghi nhận việc nhận của mình. | F-17 | TC-WF02-A3 | Covered | Không chạy tay |
| E1 | Mẫu không đủ lượng bị giữ lại; trưởng phòng yêu cầu lấy thêm; nhiệm vụ giao nhận mẫu đưa mẫu về trạng thái đã nhận. | DS-02b | TC-WF02-A4 | Covered, Drift | [Cần chạy](#e1-mẫu-không-đủ-lượng) |
| E2 | Biên bản bàn giao đã ký có sai sót được sửa bằng một biên bản mới; biên bản cũ được giữ. | DS-02d | TC-WF02-A5 | Covered, Drift | [Cần chạy](#e2-sửa-biên-bản-đã-ký) |
| E3 | Thiếu mẫu thì chờ một lần giao nhận khác, hoặc kinh doanh hủy phần thiếu. | không có | TC-WF02-E7 | Partial, Drift | [Cần chạy](#e3-thiếu-mẫu) |
| E4 | Mẫu thừa và lượng mẫu dư được ghi vào biên bản bàn giao khách xác nhận; không thêm chỉ tiêu, không đổi đơn, ở lại với mẫu tới khi khách xin lại. | không có | TC-WF02-E6 | Covered, Drift | [Cần chạy](#e4-mẫu-thừa-và-lượng-mẫu-dư) |
| E5 | Mẫu giao thầu phụ thất bại được yêu cầu lại: trưởng phòng yêu cầu lại đúng mẫu đó, mẫu giữ mã PTN và các chỉ tiêu, chờ ở trạng thái giữ lại; nhiệm vụ giao nhận mẫu đưa mẫu về trạng thái đã nhận. | không có | TC-WF02-E5 | Partial, chờ thống nhất trạng thái | [Chạy cùng WF-05](#e5-giao-thầu-phụ-thất-bại) |

Căn cứ cho từng kết luận:

- **Main.** WF-02 dựng đơn riêng có tạm ứng đã xác minh và khoản dư còn mở. Test nhận mẫu nước, tạo biên bản Draft và kiểm lệnh in bị từ chối. Sau khi ghi chữ ký trên dữ liệu QA, test tải PDF tem thành công và trưởng phòng quét tem để đưa nhiệm vụ vào hàng đợi Chemistry. Ca này chưa chỉnh nhu cầu lấy mẫu dự kiến theo thực tế bàn giao.
- **A1.** Cypress kiểm nhận nhiệm vụ, bắt đầu, đính ảnh, ký và hoàn tất. Ảnh và chữ ký được gửi qua RPC. Chưa kiểm thao tác chụp trên giao diện web hoặc ký trên điện thoại thật. Hai test Odoo kiểm khoảng cách lịch hẹn. [Test lịch hẹn](../../../src/core/modules/sol_commerce/tests/test_collection_appointment.py)
- **A3, E1, E2, E4:** test kiểm đủ điều path yêu cầu. E1, E2, E3 và E4 nằm trong test mang ID khác: A4 cho E1, A5 cho E2, E7 cho E3, E6 cho E4.
- **E3:** test kiểm mẫu chưa giao vẫn ở trạng thái chờ và được ghi vào một biên bản riêng ở lần giao sau; nhánh kinh doanh hủy phần thiếu không có test (hủy thuộc SF-02 Order cancellation).
- **E5:** test kiểm mẫu giữ mã PTN và nhiệm vụ thử nghiệm, không có nhiệm vụ mới, và sau khi lấy lại thì ở trạng thái **testing**. Business flows nói mẫu về **received**; vòng đời mẫu trong [Laboratory overview](../../functional/laboratory_module/overview.md#sample) nói về testing khi các chỉ tiêu đã bắt đầu. Test theo overview (phát hiện 5).

## Tiêu đề test không ứng với path nào

Như ở WF-01, các tiêu đề sau mang ID exception cho một kiểm tra thuộc acceptance criteria:

| Tiêu đề | Kiểm gì | Tài liệu đặt ở đâu |
| --- | --- | --- |
| TC-WF02-E1 | Mẫu không dùng được bị từ chối kèm ghi chú tình trạng, không có nhiệm vụ thử nghiệm. | Acceptance criteria của WF-02, TC-F18-03 và demo DS-02c. WF-02-E1 trong Business flows là mẫu **không đủ lượng** cần lấy thêm. |
| TC-WF02-E2 | Người ngoài phòng ban quét tem bị từ chối. | Acceptance criteria của WF-02; TC-F17-03 |
| TC-WF02-E3 | Xác nhận yêu cầu thử nghiệm không có mẫu, hoặc có mẫu không có chỉ tiêu, bị từ chối. | Acceptance criteria của WF-02; TC-F15-03 |
| TC-WF02-E4 | Biên bản bàn giao đã ký không sửa được. | Acceptance criteria của WF-02; TC-F16-03 |

## Acceptance criteria của luồng

| Tiêu chí | Browser test | Kết luận |
| --- | --- | --- |
| Mẫu không dùng được bị từ chối kèm ghi chú tình trạng và không có nhiệm vụ thử nghiệm. | TC-WF02-E1 | Covered |
| Người ngoài phòng ban quét tem bị từ chối. | TC-WF02-E2 | Covered |
| Xác nhận yêu cầu không có mẫu hoặc thiếu chỉ tiêu bị từ chối. | TC-WF02-E3 dựng yêu cầu trực tiếp. Giữ ca này ở cấu hình Laboratory cài riêng khi chuyển setup theo #485. | Covered cho điều kiện dữ liệu |
| Biên bản bàn giao đã ký không sửa được. | TC-WF02-E4 | Covered |
| Chỉ nhận mẫu khi yêu cầu ở Paid hoặc On credit. | TC-WF02-M bắt đầu ở Paid. Thiếu ca từ chối nhận mẫu của yêu cầu Draft. Xem [K1](#k1-nhận-mẫu-khi-yêu-cầu-chưa-thanh-toán). | Partial |
| Có E-commerce thì tạo yêu cầu không gắn đơn bị từ chối. | 13/17 ca dùng đường tạo trực tiếp. Cần ca kiểm riêng theo [#485](https://github.com/SoltuneMontepre/medilab/issues/485). | Missing |
| Lịch hẹn phải đủ thời gian di chuyển. | Spec WF-02 chưa kiểm. Hai test Odoo kiểm từ chối nhận cả hai nhiệm vụ cách 30 phút và cho nhận khi cách 60 phút. | Có test Odoo ở bước nhận nhiệm vụ; chưa kiểm đề xuất lịch trên UI |

## ID test case của BM04

BM04 giao cho WF-02 các tính năng F-15, F-16, F-17 và F-18, tổng cộng 12 ID test case. Tiêu đề trong spec mang 5 ID: TC-F15-02, TC-F15-03, TC-F16-01, TC-F16-02 và TC-F17-02. Các ID còn lại:

| ID | Test case trong danh sách tính năng | Được kiểm bởi |
| --- | --- | --- |
| TC-F15-01 | Nhân viên tạo yêu cầu trực tiếp trên bản Laboratory cài riêng. | `staffRequest()` tạo dữ liệu cho ca khác. Cần kiểm thao tác tạo và xác nhận trong đúng cấu hình. |
| TC-F16-03 | Biên bản đã ký không sửa được; sửa bằng biên bản mới. | TC-WF02-E4 và TC-WF02-A5 |
| TC-F17-01 | Kiểm tình trạng trước; mẫu tốt được ghi nhận đã nhận với thời gian, lượng và nơi lưu, và mỗi chỉ tiêu của mẫu có một nhiệm vụ thử nghiệm. | TC-WF02-M |
| TC-F17-03 | Người ngoài phòng ban quét tem bị từ chối. | TC-WF02-E2 |
| TC-F18-01 | Mẫu không đủ lượng bị giữ lại trước khi nhận, và trưởng phòng được báo. | TC-WF02-A4 |
| TC-F18-02 | Yêu cầu lấy thêm tạo nhiệm vụ giao nhận mẫu, ghi ai yêu cầu và lúc nào; có thêm mẫu thì mẫu về đã nhận. | TC-WF02-A4 |
| TC-F18-03 | Mẫu không dùng được bị hệ thống từ chối kèm ghi chú, không có nhiệm vụ thử nghiệm. | TC-WF02-E1 |

Trong năm ID có mặt ở tiêu đề, hai ca cần đối chiếu sâu hơn với cam kết BM04.

| ID | Khác biệt giữa các nguồn | Bằng chứng hiện có |
| --- | --- | --- |
| TC-F15-02 | Checklist #153 ghi cấp lại số theo năm. BM04 và [Laboratory overview](../../functional/laboratory_module/overview.md#sample) ghi theo tháng. BM04 còn ghi yêu cầu tạo tay bỏ qua bước Paid, trong khi quy tắc Laboratory cài riêng đưa yêu cầu sang Paid ngay khi nhân viên xác nhận. | Cypress kiểm dạng mã và hai mẫu có mã khác nhau. Test Odoo kiểm riêng việc số quay lại 0001 khi sang tháng sau. Cần nghiệm thu trạng thái của yêu cầu tạo tay ở đúng cấu hình theo Q4. [Test mã PTN](../../../src/core/modules/sol_laboratory/tests/test_lab_codes.py) · [Issue #153](https://github.com/SoltuneMontepre/medilab/issues/153) |
| TC-F16-02 | BM04 yêu cầu khách ký **trước khi in tem**. Checklist #153 chỉ nêu lưu chữ ký, thời gian, thiết bị và gửi PDF. | TC-F16-02 dùng API của điện thoại để kiểm chữ ký, thiết bị, thời gian ký, tệp PDF và thời điểm gửi. TC-WF02-M kiểm cả từ chối khi Draft lẫn tải PDF sau ký. DS-02a vẫn cần lượt ký thật trên Mobile. [Tiêu chí F-16](../feature-list/readme.md#f-16-sample-collection-and-handover-record) · [Spec WF-02](../../../src/tests/cypress/e2e/flows/wf-02-sample-reception/sample-reception.cy.js) |

## Phát hiện

1. **Dữ liệu WF-02.** 13/17 ca trong spec dùng `staffRequest()` để nhân viên giao nhận tạo yêu cầu độc lập; helper mặc định còn xác nhận yêu cầu. [Issue #485](https://github.com/SoltuneMontepre/medilab/issues/485) theo dõi việc đổi setup và dữ liệu demo sang tạo từ đơn khi có E-commerce. Q4 giữ ca tạo tay khi chỉ cài Laboratory. [Setup hiện tại](../../../src/tests/cypress/e2e/flows/wf-02-sample-reception/setup.js) · [Phạm vi và điều kiện nghiệm thu](wf-01-code-changes.md#nối-wf-01-với-wf-02-q2-q4)
2. **Nhận mẫu ở Draft.** `action_receive` có gọi `_check_sample_intake`. E-commerce kiểm khoản giữ của đơn liên kết, còn hook Laboratory chưa kiểm trạng thái của yêu cầu không có đơn. Dùng kịch bản [K1](#k1-nhận-mẫu-khi-yêu-cầu-chưa-thanh-toán) để kiểm riêng hai cấu hình. [Nhận mẫu](../../../src/core/modules/sol_laboratory/models/sample_collection/sample.py) · [Hook Laboratory](../../../src/core/modules/sol_laboratory/models/sample_collection/test_request.py)
3. **Ký trước khi in tem.** Laboratory 20.0.1.59.0 kiểm chữ ký của biên bản chứa đúng mẫu ở cả nút Print Labels và khi kết xuất báo cáo. Nếu giao nhận nhiều đợt, nút trên yêu cầu chỉ in tem cho mẫu đã được ký nhận. [F-16](../feature-list/readme.md#f-16-sample-collection-and-handover-record) · [Báo cáo tem mẫu](../../../src/core/modules/sol_laboratory/models/sample_collection/sample_label.py)
4. **Thiết bị ký.** Đường ký của khách nằm trên Medilab Mobile. Chuẩn bị điện thoại hoặc emulator cho DS-02a và DS-02d. Chỉ đánh dấu đạt khi khách đã ký và người kiểm đã thấy biên bản Signed. [Chức năng ký](../../functional/laboratory_module/applications/medilab-mobile.md) · [Chạy ứng dụng](../../workflows/running-mobile-app.md)
5. **Trạng thái E5.** Business flows ghi Received. Vòng đời mẫu, code và Cypress đưa mẫu về Testing khi chỉ tiêu đã bắt đầu. Giữ cả hai căn cứ để chủ nghiệp vụ chốt kết quả mong đợi. [Business flows](../../functional/business-flows.md#wf-02-sample-reception-and-handover) · [Vòng đời mẫu](../../functional/laboratory_module/overview.md#sample)
6. **ID path.** A4, A5, E7 và E6 trong tiêu đề lần lượt kiểm E1, E2, E3 và E4. Bốn tiêu đề E1–E4 lại dành cho acceptance criteria. Xem bảng đối chiếu phía trên.
7. **Thời gian di chuyển.** Đã có hai test Odoo về việc nhận nhiệm vụ cách nhau 30 và 60 phút. Vẫn thiếu kiểm chứng qua giao diện về việc đề xuất một lịch khả thi. [Test lịch hẹn](../../../src/core/modules/sol_commerce/tests/test_collection_appointment.py)
8. **Nhu cầu dự kiến và thực nhận.** TC-WF02-M chỉ đọc lượng dự kiến. TC-WF02-E6 ghi phần thừa. Khi chạy tay, ghi một chênh lệch thực tế trên biên bản và đối chiếu với nhu cầu ban đầu của mẫu.

## Chạy tay

Đăng nhập vào địa chỉ của bản demo local bằng mật khẩu demo. Mỗi tài khoản dùng một browser profile hoặc cửa sổ ẩn danh riêng:

| Tài khoản | Vai trò |
| --- | --- |
| `demo.sample_delivery_staff` | Nhân viên giao nhận mẫu Vo Van Tai |
| `demo.head_of_department` | Trưởng phòng Chemistry |
| `demo.head_of_sales` | Trưởng phòng kinh doanh, lập đơn chuẩn bị cho các exception |
| `demo.sales` | Nhân viên kinh doanh, xác nhận đơn chuẩn bị |
| `portal.anphu` | Khách Công ty TNHH Nước Giải Khát An Phú, được mua nợ, trên portal |

Ghi Đạt, Không đạt hoặc Bị chặn vào cột Kết quả; ghi vào cột Ghi chú điểm khác biệt và mã các bản ghi. Khi một bước kiểm tiêu chí của một tính năng, đối chiếu với text tiêu chí trong [danh sách tính năng](../feature-list/readme.md).

### Main path

Tiếp tục đơn của [main path WF-01](wf-01-order-to-test-request.md#main-path): yêu cầu thử nghiệm đã ở Paid, có hai mẫu đang chờ là nước đóng chai (Lead (Pb)) và bắp cải (Chlorpyrifos), đều do Chemistry thử. Khách mang mẫu tới phòng thí nghiệm, không qua nhiệm vụ giao nhận mẫu. Nếu cùng đơn bị giữ ở Confirmed sau khi trả đủ 30%, ghi Bị chặn tại điểm nối với WF-01. Các exception vẫn có thể chạy trên đơn riêng.

| Bước | Tài khoản | Thao tác | Kết quả mong đợi |
| ---: | --- | --- | --- |
| 1 | demo.sample_delivery_staff | Mở đúng yêu cầu sinh từ đơn WF-01. Đối chiếu hai dòng mẫu với báo giá đã chấp nhận. | Yêu cầu ở Paid dù đơn còn 70% phải thu. Hai mẫu ở Expected, mỗi mẫu có mã PTN riêng dạng `PTN.NN.TT.####` (năm hai chữ số, tháng và số thứ tự bốn chữ số). |
| 2 | demo.sample_delivery_staff | Mở mẫu nước, xem tab nhu cầu lấy mẫu dự kiến. | Hiện số mẫu, chai/lọ và lượng mẫu mà phương pháp thử cần, đúng như trên báo giá. |
| 3 | demo.sample_delivery_staff | Trên mẫu nước, chọn Physical state Liquid nếu còn trống, Condition Good, lượng nhận "500 ml", nơi lưu "Tủ lạnh 2", đính một ảnh vào mục ảnh, rồi bấm Receive. | Mẫu chuyển sang Received, ghi thời gian và người nhận; yêu cầu chuyển sang Sample Received. Nếu Physical state trống mà vẫn bấm Receive thì bị từ chối. |
| 4 | demo.sample_delivery_staff | Làm như bước 3 cho mẫu bắp cải, Physical state Solid, lượng "1 kg". | Mẫu chuyển sang Received. |
| 5 | demo.sample_delivery_staff | Mở `/odoo/handover-records`, tạo biên bản cho yêu cầu: người giao "Phạm Thị Hoa", người nhận Vo Van Tai, một dòng cho mỗi mẫu với số mẫu thực tế, lượng và tình trạng Good; ghi ít nhất một chênh lệch thực nhận so với dự kiến; lưu. | Mỗi dòng hiện số mẫu dự kiến lấy từ báo giá; chênh lệch giữa dự kiến và thực tế được ghi; biên bản ở trạng thái Draft. |
| 6 | demo.sample_delivery_staff | Trên yêu cầu thử nghiệm, bấm Print labels khi biên bản chưa được ký. | Theo rule của F-16: bị từ chối vì khách chưa ký. Nếu tem vẫn in được thì ghi Không đạt (phát hiện 3). |
| 7 | Khách, trên Medilab Mobile của nhân viên | Khách xác nhận mẫu thực tế và ký biên bản. | Biên bản Signed, lưu chữ ký, thời gian và thiết bị; email kèm PDF nằm trong hàng đợi email. Không có điện thoại thì ghi Bị chặn (phát hiện 4). |
| 8 | demo.sample_delivery_staff | Bấm Print labels, mở PDF. | Mỗi tem có mã PTN, mã yêu cầu, ngày phải có kết quả và mã QR; không có tên khách hay tên mẫu của khách. |
| 9 | demo.sample_delivery_staff | Mở màn hình quét tem (menu Laboratory, Samples, Scan Label) và nhập mã PTN của mẫu nước. | Bị từ chối: nhân viên giao nhận mẫu không thuộc phòng ban thử mẫu. |
| 10 | demo.head_of_department | Mở màn hình quét tem, nhập lần lượt mã PTN của hai mẫu. | Mỗi lần quét có thông báo; tab bàn giao của mẫu ghi Chemistry, thời gian và người nhận; mỗi chỉ tiêu có một nhiệm vụ thử nghiệm đang mở trong hàng đợi của Chemistry. Ghi mã nhiệm vụ để WF-03 tiếp tục mẫu nước và WF-05 theo dõi mẫu bắp cải gửi thầu phụ. |

**Lượt @Browser ngày 27-11-2026 · Đơn S00012, YC.26.11.0051 · Đã chạy đủ 10 bước.** Claude chạy trên demo local cổng 8069, checkout `b9f6259f` của [#705](https://github.com/SoltuneMontepre/medilab/pull/705), tài khoản demo.sample_delivery_staff. Đơn còn nợ 70%. **PO xác nhận:** ☐ Chờ duyệt.

| Bước | Kết quả | Ghi chú | Ảnh |
| ---: | --- | --- | --- |
| 1 | **Đạt** | YC.26.11.0051 ở Paid dù số dư 677.600 ₫ còn mở. Hai mẫu Expected: nước PTN.26.11.0090 và bắp cải PTN.26.11.0091. | [Đổi tài khoản](evidence/2026-11-27-browser/DOI-TK-03-nhan-vien-giao-nhan-mau.jpg) · [Danh sách](evidence/2026-11-27-browser/WF02-01a-danh-sach-yeu-cau-Paid.jpg) · [Hai mẫu](evidence/2026-11-27-browser/WF02-01b-hai-mau-Expected.jpg) |
| 2 | **Đạt** | Expected Sampling của mẫu nước: 1 mẫu, chai polyethylene, acid hóa bằng HNO₃ đến pH dưới 2, 500 mL, TCVN 7602:2007. | [Mở mẫu](evidence/2026-11-27-browser/WF02-02a-mo-mau-nuoc.jpg) · [Nhu cầu lấy mẫu](evidence/2026-11-27-browser/WF02-02b-nhu-cau-lay-mau.jpg) |
| 3 | **Đạt phần nhận mẫu, chưa đính ảnh** | Bấm Receive khi chưa điền thì Odoo báo "Enter the amount received and the condition of PTN.26.11.0090"; thông báo không nhắc tới Physical State. Sau khi chọn Liquid, 500 ml, Good, Tủ lạnh 2, mẫu chuyển Received lúc 18:07. Chưa đính ảnh. | [Từ chối](evidence/2026-11-27-browser/WF02-03a-tu-choi-khi-thieu-thong-tin.jpg) · [Nút Receive](evidence/2026-11-27-browser/WF02-03b-nut-receive-mau-nuoc.jpg) · [Đã nhận](evidence/2026-11-27-browser/WF02-03c-mau-nuoc-da-nhan.jpg) |
| 4 | **Đạt phần nhận mẫu** | Bắp cải: Solid, 1 kg, Good, Tủ lạnh 2; mẫu chuyển Received lúc 18:09 và yêu cầu chuyển Sample Received. Audit log của mẫu ghi một Sample Handover tới Chemistry ngay khi nhận. | [Mở mẫu](evidence/2026-11-27-browser/WF02-04a-mo-mau-bap-cai.jpg) · [Nút Receive](evidence/2026-11-27-browser/WF02-04b-nut-receive-mau-bap-cai.jpg) · [Đã nhận](evidence/2026-11-27-browser/WF02-04c-mau-bap-cai-da-nhan.jpg) |
| 5 | **Đạt** | BBGN.2026.0005 cho YC.26.11.0051, người giao Phạm Thị Hoa, người nhận Vo Van Tai. Dòng nước: dự kiến 1, thực nhận 2, thừa 1, 500 ml, Good. Dòng bắp cải: dự kiến 0, thực nhận 1, 1 kg, Good. Lưu xong ở Draft. | [Nút New](evidence/2026-11-27-browser/WF02-05a-nut-new-bien-ban.jpg) · [Form mới](evidence/2026-11-27-browser/WF02-05b-form-bien-ban-moi.jpg) · [Nút Save](evidence/2026-11-27-browser/WF02-05c-nut-save-hai-dong.jpg) · [Draft](evidence/2026-11-27-browser/WF02-05d-bien-ban-Draft.jpg) |
| 6 | **Đạt F-16** | Print Labels khi biên bản còn Draft bị từ chối: "The customer must sign the handover record for each sample before printing its label." | [Nút](evidence/2026-11-27-browser/WF02-06a-nut-print-labels-truoc-ky.jpg) · [Từ chối](evidence/2026-11-27-browser/WF02-06b-tu-choi-in-truoc-ky.jpg) |
| 7 | **Đạt** | Trên Pixel 5, Medilab Mobile bản dev, tài khoản demo.sample_delivery_staff: Menu, Biên bản giao nhận mẫu, BBGN.2026.0005, Cho khách hàng ký, ký vào khung, Tiếp tục, Xác nhận và ký. Web hiện Signed, Signed At 18:40, thiết bị Pixel 5, chữ ký và BBGN.2026.0005.pdf. Email "BBGN.2026.0005" gửi contact@nuocuongsach.example nằm trong hàng đợi. Trên app, dòng bắp cải ghi "1 mẫu dự kiến" trong khi web ghi 0. | [Đổi tài khoản trên app](evidence/2026-11-27-browser/DOI-TK-04-mobile-nhan-vien-giao-nhan.png) · [Menu](evidence/2026-11-27-browser/WF02-07b-mobile-menu-bien-ban.png) · [Chọn biên bản](evidence/2026-11-27-browser/WF02-07c-mobile-chon-bien-ban.png) · [Cho khách hàng ký](evidence/2026-11-27-browser/WF02-07d-mobile-nut-cho-khach-ky.png) · [Chữ ký](evidence/2026-11-27-browser/WF02-07e1-mobile-chu-ky-nut-tiep-tuc.png) · [Xác nhận và ký](evidence/2026-11-27-browser/WF02-07e2-mobile-nut-xac-nhan-va-ky.png) · [Web: Signed](evidence/2026-11-27-browser/WF02-07g-web-bien-ban-Signed.jpg) |
| 8 | **Đạt một phần** | Sau khi ký, Print Labels tải PDF hai trang cho PTN.26.11.0090 và 0091. Mỗi trang có mã yêu cầu YC.26.11.0051 và "Due 12/02/2026", không có tên khách hay tên mẫu. Khi trích chữ từ PDF, mã PTN chỉ ra "PTN.26.11.00"; cần mở PDF để xem mã có bị cắt trên tem không. Chưa kiểm mã QR. | [Nút](evidence/2026-11-27-browser/WF02-08a-nut-print-labels-sau-ky.jpg) · [PDF tem](evidence/2026-11-27-browser/WF02-08-Sample-Label-YC.26.11.0051.pdf) |
| 9 | **Đạt** | Nhân viên giao nhận mẫu quét PTN.26.11.0090 bị từ chối: "PTN.26.11.0090 has no handover to Sample reception." | [Scan Label](evidence/2026-11-27-browser/WF02-09a-man-hinh-scan-label.jpg) · [Từ chối](evidence/2026-11-27-browser/WF02-09b-giao-nhan-bi-tu-choi.jpg) |
| 10 | **Đạt** | demo.head_of_department quét lần lượt hai mã. Thông báo "Chemistry received PTN.26.11.0091." hiện sau lần quét thứ hai; lần đầu không kịp chụp thông báo. Hai bàn giao tới Chemistry ghi nhận lúc 18:43 bởi trưởng phòng. Hai nhiệm vụ thử nghiệm đang mở: 117 "PTN.26.11.0090: Lead (Pb)" cho WF-03 và 118 "PTN.26.11.0091: Chlorpyrifos" cho WF-05. Trưởng phòng không mở được danh sách Test Requests (Access Error), nên vào từ danh sách Samples. | [Đổi tài khoản](evidence/2026-11-27-browser/DOI-TK-05-truong-phong.jpg) · [Quét mẫu nước](evidence/2026-11-27-browser/WF02-10a-nut-receive-mau-nuoc.jpg) · [Sau quét](evidence/2026-11-27-browser/WF02-10b-sau-quet-mau-nuoc.jpg) · [Thông báo](evidence/2026-11-27-browser/WF02-10c-thong-bao-mau-bap-cai.jpg) |

### Đơn chuẩn bị cho các exception

Mỗi exception dùng một đơn riêng do Sales lập cho An Phú. Kiểm trước khách đã được đánh dấu cho mua nợ.

1. Trưởng phòng kinh doanh tạo và phụ trách đơn cho An Phú. Thêm Lead (Pb) trên Bottled water và số mẫu theo từng ca.
2. Trong Send quotation, chọn No advance và gửi báo giá. Với đơn do Sales tạo, Sales trình báo giá cho khách tại quầy.
3. Trưởng phòng kinh doanh xác nhận đơn đã gửi. Ghi mã yêu cầu thử nghiệm và kiểm **On credit**. Nếu dùng đơn do khách đặt trên portal, để khách chấp nhận báo giá trên portal trước khi Sales xác nhận.

### E1 Mẫu không đủ lượng

Đơn chuẩn bị có một mẫu.

| Bước | Tài khoản | Thao tác | Kết quả mong đợi | Kết quả | Ghi chú |
| ---: | --- | --- | --- | --- | --- |
| 1 | demo.sample_delivery_staff | Mở mẫu, chọn Physical state Liquid, Condition Insufficient, lượng "50 ml", ghi chú "Chỉ có 50 ml". | Nút Receive không còn, thay bằng Put On Hold. | | Mẫu: |
| 2 | demo.sample_delivery_staff | Bấm Put On Hold. | Mẫu ở On Hold, chưa có thời gian nhận; yêu cầu vẫn On credit; không có nhiệm vụ thử nghiệm. | | |
| 3 | demo.head_of_department | Mở hộp thư Odoo. | Có thông báo mẫu không đủ lượng. | | |
| 4 | demo.head_of_department | Mở mẫu và bấm Collect Again. | Mẫu ghi người yêu cầu và thời gian; một nhiệm vụ giao nhận mẫu "Collect … again" vào hàng đợi của nhân viên giao nhận mẫu. | | |
| 5 | demo.sample_delivery_staff | Mở `/odoo/awaiting-tasks`, nhận nhiệm vụ; mở nó trong `/odoo/my-tasks`, nhập lượng "500 ml" và bấm Receive More. | Mẫu chuyển sang Received; yêu cầu sang Sample Received; nhiệm vụ giao nhận mẫu xong; mẫu có một nhiệm vụ thử nghiệm ở Chemistry. | | |

### E2 Sửa biên bản đã ký

Đơn chuẩn bị có một mẫu, đã nhận ở tình trạng tốt như bước 3 của main path. Bước 2 và 4 cần Medilab Mobile (phát hiện 4).

| Bước | Tài khoản | Thao tác | Kết quả mong đợi | Kết quả | Ghi chú |
| ---: | --- | --- | --- | --- | --- |
| 1 | demo.sample_delivery_staff | Tạo biên bản bàn giao cho mẫu với lượng sai "50 ml". | Biên bản Draft. | | Biên bản 1: |
| 2 | Khách, trên Medilab Mobile | Ký biên bản 1. | Biên bản 1 Signed. | | |
| 3 | demo.sample_delivery_staff | Mở biên bản 1 và thử sửa lượng. | Các trường chỉ đọc; không sửa được. | | |
| 4 | demo.sample_delivery_staff, khách | Tạo biên bản 2 với lượng đúng "500 ml"; khách ký trên Medilab Mobile. | Biên bản 2 Signed; biên bản 1 vẫn Signed với lượng "50 ml". | | Biên bản 2: |

### E3 Thiếu mẫu

Đơn chuẩn bị có hai mẫu: ở tab mẫu của đơn thêm hai mẫu Bottled water và gắn mỗi mẫu một dòng Lead (Pb) trước khi gửi báo giá.

| Bước | Tài khoản | Thao tác | Kết quả mong đợi | Kết quả | Ghi chú |
| ---: | --- | --- | --- | --- | --- |
| 1 | demo.sample_delivery_staff | Nhận mẫu 1 ở tình trạng tốt; tạo biên bản bàn giao chỉ có mẫu 1. | Mẫu 1 Received; mẫu 2 vẫn Expected và không nằm trong biên bản nào. | | Mẫu 1, 2: |
| 2 | demo.sample_delivery_staff | Ở lần giao sau, nhận mẫu 2 và tạo một biên bản mới cho nó. | Mẫu 2 Received; mỗi mẫu nằm trong một biên bản riêng; yêu cầu có hai biên bản. | | |

Nhánh kinh doanh hủy phần thiếu thuộc SF-02 Order cancellation, không chạy ở đây.

### E4 Mẫu thừa và lượng mẫu dư

Đơn chuẩn bị có một mẫu.

| Bước | Tài khoản | Thao tác | Kết quả mong đợi | Kết quả | Ghi chú |
| ---: | --- | --- | --- | --- | --- |
| 1 | demo.sales | Mở đơn, ghi lại tổng tiền và các dòng. | | | Tổng tiền: |
| 2 | demo.sample_delivery_staff | Tạo biên bản bàn giao cho mẫu với số mẫu thực tế 2, lượng "2 chai 500 ml", lượng mẫu dư "Dư khoảng 300 ml"; lưu. | Dòng hiện số mẫu dự kiến 1, thực tế 2, thừa 1, và lượng mẫu dư. | | |
| 3 | Khách, trên Medilab Mobile | Ký biên bản. | Biên bản Signed. Không có điện thoại thì ghi Bị chặn và làm tiếp bước 4. | | |
| 4 | demo.sales, demo.sample_delivery_staff | Xem lại đơn và các chỉ tiêu của mẫu. | Không thêm chỉ tiêu nào; đơn giữ nguyên dòng và tổng tiền. | | |

### E5 Giao thầu phụ thất bại

Exception này cần một mẫu đã nằm trong phiếu gửi thầu phụ đã gửi, nên chạy khi tới WF-05 Outsourced testing, trên một mẫu gửi thầu phụ riêng, không dùng mẫu của main path. Ghi mã mẫu, ID chỉ tiêu và trạng thái trước khi giao thất bại và sau khi lấy lại. Giữ kết quả trạng thái ở mức chờ đối chiếu với phát hiện 5.

### K1 Nhận mẫu khi yêu cầu chưa thanh toán

Ghi kết quả riêng cho từng cấu hình. Ca từ chối xác nhận đơn chỉ chứng minh chốt tạm ứng của đơn. Ca có yêu cầu Draft mới kiểm được chốt nhận mẫu.

| Cấu hình | Chuẩn bị và thao tác | Kết quả mong đợi | Kết quả |
| --- | --- | --- | --- |
| Có E-commerce | Với khách không mua nợ, gửi báo giá có tạm ứng. Khi chưa trả đủ, thử xác nhận đơn và kiểm yêu cầu liên kết. | Việc xác nhận bị từ chối; đơn chưa sinh yêu cầu thử nghiệm. | |
| Laboratory cài riêng | Nhân viên giao nhận tạo yêu cầu Draft, lưu một mẫu có đủ chỉ tiêu, tình trạng Good, lượng và nơi lưu. Thử nhận mẫu trước khi xác nhận yêu cầu. | Yêu cầu vẫn Draft, mẫu vẫn Expected và chưa có thời gian nhận. | |
| Laboratory cài riêng | Xác nhận cùng yêu cầu rồi nhận lại chính mẫu đó. | Yêu cầu sang Paid sau khi xác nhận. Lần nhận sau thành công và yêu cầu sang Sample Received. | |

## Tài liệu liên quan

- [Kiểm chứng luồng chính](readme.md)
- [WF-01 Order to confirmed test request](wf-01-order-to-test-request.md)
- [Business flows](../../functional/business-flows.md#wf-02-sample-reception-and-handover)
- [Sample delivery staff](../../functional/laboratory_module/features/sample-delivery-staff.md)
- [Head of department](../../functional/laboratory_module/features/head-of-department.md)
- [Laboratory overview](../../functional/laboratory_module/overview.md)
