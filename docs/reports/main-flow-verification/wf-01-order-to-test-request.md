# WF-01 Order to confirmed test request

Kiểm chứng WF-01 Order to confirmed test request theo [phương pháp](readme.md#phương-pháp) của đợt kiểm chứng luồng chính. Luồng được mô tả trong [Business flows](../../functional/business-flows.md#wf-01-order-to-confirmed-test-request).

## Lượt chạy browser test

[`order-to-test-request.cy.js`](../../../src/tests/cypress/e2e/flows/wf-01-order-to-test-request/order-to-test-request.cy.js) chạy trong Cypress App với Chrome ngày 16-11-2026 tại commit `e7bd7697`: 31 đạt, không có test fail, pending hay skipped, trong 4 phút 30 giây.

Cũng ngày 16-11, sau khi tách spec trên nhánh `refactor/feature-ownership`, lượt chạy thường ghi nhận 23 ca WF-01 đạt. Một lượt bật watch mode ghi nhận 7/7 ca path đạt. Hai lượt này khác phạm vi và dùng mã đang chỉnh sửa. [PR #608](https://github.com/SoltuneMontepre/medilab/pull/608) đã đưa cách tách bốn spec vào `main`.

Đối chiếu dùng mã `899b6e7d`. Các bảng dưới đây đánh giá assertion trong bốn spec hiện hành. Kết quả thao tác qua giao diện trên demo nằm ở bảng chạy tay dưới đây. Lượt này chưa chạy lại Cypress. [Bố cục browser test](../../../src/tests/cypress/e2e/README.md)

## Các path

| Path | Tài liệu | BM04 | Browser test | Kết luận | Chạy tay |
| --- | --- | --- | --- | --- | --- |
| Main | Khách hàng đặt hàng trên portal; nhân viên kinh doanh nhận đơn, xác nhận cách thử và nhu cầu lấy mẫu dự kiến, xin Trưởng phòng kinh doanh duyệt khi vượt ngưỡng, rồi gửi báo giá kèm yêu cầu tạm ứng; khách trả tạm ứng trực tuyến; nhân viên kinh doanh xác nhận đơn, hệ thống tạo yêu cầu thử nghiệm và xác nhận nó sang Paid; khách được đưa mẫu, có thể bắt đầu giao nhận mẫu. Phần còn lại thu ở SF-01, không chặn bước nào. | DS-01a | TC-WF01-M | Partial | [Không đạt Q3 trên đơn A](#main-path). Lượt local dùng chuyển khoản A4. |
| A1 | Nhân viên kinh doanh tạo đơn cho khách gọi điện hoặc mang mẫu tới; mẫu chờ ở quầy nhận mẫu cho tới khi yêu cầu thử nghiệm được thanh toán. | F-05 | TC-WF01-A1 | Partial | Không chạy tay |
| A2 | Khách chưa đăng nhập gửi giỏ hàng kèm thông tin và địa chỉ email. | F-04 | TC-WF01-A2 | Covered | Không chạy tay |
| A3 | Khách quen đặt lại một đơn đã hoàn tất, hoặc nhân viên kinh doanh tạo đơn từ đơn thường dùng của khách. | F-04 | TC-WF01-A3 | Covered | Không chạy tay |
| A4 | Sales ghi nhận khoản chuyển khoản hoặc tiền mặt, kế toán xác minh rồi Sales xác nhận đơn. | DS-01e | TC-SF01-A2 kiểm nhánh tiền mặt | Partial | Đã ghi nhận chuyển khoản và xác minh tạm ứng trên cùng đơn A ở [bước 8–11](#main-path). |
| A5 | Trưởng phòng kinh doanh gửi không tạm ứng cho khách mua nợ. Đơn có thể tiếp tục, yêu cầu ở On credit. | không có | TC-WF01-A5 kiểm đơn portal | Partial | Không chạy tay |
| E1 | Khách từ chối báo giá kèm lý do; nhân viên kinh doanh sửa và gửi phiên bản mới, khách chấp nhận. | DS-01b | TC-WF01-A4 | Covered, Drift | [Cần chạy](#e1-báo-giá-bị-từ-chối) |
| E2 | Báo giá quá hạn thanh toán và bị đánh dấu hết hạn; nhân viên kinh doanh gia hạn; khách thanh toán trong hạn mới. | DS-01c | TC-WF01-A6 | Partial, Drift | [Cần chạy](#e2-báo-giá-quá-hạn) |
| E3 | Trưởng phòng kinh doanh từ chối báo giá vượt ngưỡng kèm lý do; nhân viên kinh doanh điều chỉnh và xin duyệt lại; Trưởng phòng kinh doanh duyệt. | DS-01d | không có | Missing | [Bị chặn](#e3-báo-giá-bị-trưởng-phòng-kinh-doanh-từ-chối) |

Căn cứ cho từng kết luận:

- **Main.** TC-WF01-M kiểm yêu cầu tạm ứng và màn hình chờ PayOS. Trên local, kế toán xác minh chuyển khoản 30% của cùng đơn. Test kiểm yêu cầu thử nghiệm ở Paid, yêu cầu số dư còn mở và Sales thấy nút lấy mẫu. Callback PayOS thật và bước duyệt vượt ngưỡng còn cần bằng chứng riêng.
- **A1.** Đơn do Sales tạo có ngay người phụ trách và trạng thái Claimed (**Đã có người phụ trách**). Đơn khách gửi từ portal mới đi qua **Đơn chưa có người phụ trách** và nút **Nhận phụ trách**. TC-WF01-A1 kiểm nguồn đơn, giá danh mục và người phụ trách. Ca này chưa kiểm thời điểm thu tiền hay nhận mẫu. [Quy tắc lập đơn](../../functional/ecommerce_module/features/sales.md) · [Bản dịch](../../../src/core/modules/sol_commerce/i18n/vi.po)
- **A2.** TC-WF01-A2 gửi giỏ khi chưa đăng nhập, rồi đọc lại đơn theo email vừa nhập. Assertion kiểm đơn ở Submitted, nguồn Portal và chưa có người phụ trách. Kết luận Covered ở A2 dựa trên các assertion này. Báo cáo chưa có kết quả chạy tay cho nhánh đó.
- **A4.** Wizard Record payment cho Sales ghi cả tiền mặt lẫn chuyển khoản. TC-SF01-A2 kiểm Sales ghi tiền mặt và kế toán xác minh. Còn thiếu lượt chuyển khoản xuyên suốt trên cùng đơn WF-01. [Test thu tiền](../../../src/tests/cypress/e2e/flows/sf-01-payment-collection/payment-collection.cy.js)
- **E1 và E2.** Test sửa báo giá sau khi khách từ chối mang ID A4. Test gia hạn mang ID A6, kiểm hạn của yêu cầu tạm ứng và dừng trước khi khách trả tiền.

## Độ phủ của sơ đồ

Sơ đồ WF-01 có hai trang. Đối chiếu tại `899b6e7d` cho kết quả sau.

| Nguồn | Các nhánh cần lưu ý khi kiểm |
| --- | --- |
| Trang **Workflow** trong draw.io | A1 đã có lối vào từ khách gọi hoặc mang mẫu tới, qua bước Sales tạo đơn rồi nhập luồng ở bước kiểm cách thử và nhu cầu mẫu. Còn thiếu các nhánh riêng cho A2 (khách vãng lai), A3 (đặt lại hoặc dùng mẫu đơn), A5 (gửi không tạm ứng cho khách mua nợ) và E2 (báo giá quá hạn). Nhãn kết thúc có On credit nhưng chưa vẽ đường A5 dẫn tới đó. |
| Trang **Demo scenarios** | DS-01a đến DS-01e lần lượt minh họa Main, E1, E2, E3 và A4 của BM04. E2 xuất hiện ở DS-01c. |
| Mermaid trong Business flows | Phần chữ liệt kê chín path. Sơ đồ còn thiếu cả lối vào A1 của Sales và bốn nhánh A2, A3, A5, E2. |

Đã tải trang WF-01 và hai SVG từ GitHub Pages. HTML trùng với nhánh `gh-pages` ở `c57807ad`. Hai SVG trùng từng byte với bản xuất trong `main`. Các nhánh còn thiếu nằm ở sơ đồ nguồn. [Trang WF-01 đã xuất bản](https://soltunemontepre.github.io/medilab/wf-01/) · [Nguồn draw.io](../activity-diagram/final/Core%20flows/WF-01%20Order%20to%20confirmed%20test%20request.drawio) · [Business flows](../../functional/business-flows.md#wf-01-order-to-confirmed-test-request)

## Acceptance criteria của luồng

Đối chiếu assertion của các spec với [Business flows](../../functional/business-flows.md#wf-01-order-to-confirmed-test-request) và [tiêu chí tính năng](../feature-list/readme.md).

| Tiêu chí | Browser test | Kết luận |
| --- | --- | --- |
| Cách thử mặc định không dùng được thì không bao giờ bị thay thế ngầm. | không có; TC-WF01-M chỉ kiểm cách thử mặc định được điền sẵn | Missing |
| Báo giá vượt ngưỡng duyệt không gửi được trước khi Trưởng phòng kinh doanh duyệt, trừ khi chính Trưởng phòng kinh doanh soạn. | không có | Missing |
| Giỏ hàng gửi không có địa chỉ email bị từ chối. | TC-F04-03 | Covered |
| Nội dung đơn đã xác nhận chỉ đổi qua báo giá sửa đổi mà khách chấp nhận. | TC-WF01-M từ chối đổi ngày hiệu lực; TC-F06-02 từ chối sửa một dòng của báo giá đã gửi | Partial |
| Phiên bản cũ của báo giá đã sửa không gửi hay xác nhận được. | TC-F06-02 từ chối gửi và sửa; chưa thử xác nhận | Partial |
| Xác nhận đơn sau khi tạm ứng đã xác minh đủ, yêu cầu sang Paid hoặc On credit. | TC-WF01-M kiểm Paid trên cùng đơn còn nợ 70%. TC-WF01-A5 kiểm On credit. | Covered cho hai trạng thái |
| Yêu cầu từ đơn do hệ thống xác nhận. | TC-WF01-A5 đọc trạng thái On credit. Chưa có assertion từ chối người dùng xác nhận tay yêu cầu từ đơn. | Partial |
| Chỉ khách được mua nợ mới nhận báo giá không tạm ứng. | TC-WF01-A5 kiểm khách đủ điều kiện. Chưa thấy ca từ chối khách không có cờ mua nợ khi Trưởng phòng kinh doanh gửi. | Partial |
| Khách hàng khác mở báo giá, hóa đơn hay kết quả bị từ chối. | TC-F03-03 | Covered |

TC-F06-03 kiểm báo giá không có dòng và dòng không có loại mẫu. Khi dòng đã có loại mẫu nhưng chưa gắn mẫu, việc gửi báo giá có thể gắn mẫu tương ứng. [Spec báo giá](../../../src/tests/cypress/e2e/flows/wf-01-order-to-test-request/quotation.cy.js)

## ID test case của BM04

Năm tính năng bắt buộc F-04, F-05, F-06, F-09 và F-10 có 15 ID. Có 9 ID xuất hiện trong tiêu đề Cypress tại `899b6e7d`. Với 6 ID còn lại, đối chiếu nội dung như sau.

| ID | Test case trong BM04 | Được kiểm bởi |
| --- | --- | --- |
| TC-F04-01 | Khách chưa đăng nhập gửi giỏ hàng kèm thông tin. | TC-WF01-A2 |
| TC-F05-01 | Nhân viên kinh doanh nhận một đơn đã gửi hoặc tạo đơn cho khách gọi điện. | TC-WF01-M và TC-WF01-A1 |
| TC-F09-01 | BM04 ghi tạo hóa đơn khi gửi báo giá. | TC-WF01-M kiểm có một yêu cầu tạm ứng và chưa có hóa đơn. Cần đồng bộ BM04 với [Payment requests](../../specs/payment-requests.md). |
| TC-F09-02 | Khoản trực tuyến nằm trong số dư còn phải trả. Tiền mặt hoặc chuyển khoản chỉ được tính khi kế toán xác minh. | TC-SF01-A2 kiểm tiền mặt; cần đối chiếu các phương thức còn lại. |
| TC-F09-03 | PayOS gửi lại cùng thông báo chỉ tạo một khoản thanh toán. | TC-SF01-E4 trong [SF-01](../../../src/tests/cypress/e2e/flows/sf-01-payment-collection/payment-collection.cy.js). |
| TC-F10-03 | Người xin duyệt không tự duyệt được; báo giá bị từ chối quay về kèm lý do; báo giá đang chờ duyệt không sửa được. | không có |

TC-F10-01 minh họa vì sao cần đọc assertion. BM04 yêu cầu cả duyệt báo giá vượt ngưỡng trước khi gửi và chuyển nhu cầu mẫu sang yêu cầu thử nghiệm. Ca Cypress cùng tên kiểm số mẫu dự kiến bằng 6 và hai nhóm nhu cầu, còn bước duyệt thuộc phát hiện 1. Chi tiết dữ liệu trong checklist #152 giúp dựng ca thử. Kết luận cho TC-F10-01 còn thiếu bằng chứng về bước duyệt. [F-10](../feature-list/readme.md#f-10-quotation-approval-and-order-confirmation) · [Spec xác nhận đơn](../../../src/tests/cypress/e2e/flows/wf-01-order-to-test-request/payment-and-confirmation.cy.js) · [Issue #152](https://github.com/SoltuneMontepre/medilab/issues/152)

WF-01 cũng sở hữu F-07, tính năng ngoài nhóm bắt buộc của BM04. Khi tính độ phủ WF-01 chỉ đếm các tiêu chí thuộc luồng, kể cả khi assertion nằm trong SF-01.

## Phát hiện

Các số dưới đây khớp với bảng quyết định trong [WF-01 Việc code theo quyết định](wf-01-code-changes.md).

1. **Duyệt báo giá.** Q1 miễn duyệt báo giá do Trưởng phòng kinh doanh soạn. Chưa có chốt gửi vượt ngưỡng của nhân viên kinh doanh. WF-01-E3 còn chờ [#414](https://github.com/SoltuneMontepre/medilab/issues/414) và [cách đo ngưỡng](../../../questions/ecommerce.md).
2. **Ghi nhận tiền.** Đã có Record payment trên đơn, hỗ trợ tiền mặt và chuyển khoản. Kế toán xác minh khoản đã ghi. Có thể khép phát hiện cũ về thiếu thao tác. Vẫn cần chạy DS-01e trên cùng một đơn. [Wizard ghi nhận tiền](../../../src/core/modules/sol_commerce/models/invoicing/payment_collection.py)
3. **Số dư.** Q3 cho nhận mẫu và thử nghiệm sau khi đủ tạm ứng. S00012 từng bị giữ bởi điều khoản `before_collection` trước bản sửa #705. Đã kiểm lại trên demo và có test Odoo cho phép bắt đầu lấy mẫu, nhận mẫu và giữ khoản nợ còn mở. [Test số dư](../../../src/core/modules/sol_commerce/tests/test_balance_due.py)
4. **ID.** A5 đã đúng ID. Hai ca từ chối và hết hạn vẫn mang A4 và A6 thay cho E1 và E2.
5. **Cùng mã đơn.** TC-WF01-M đã đi trọn đơn do khách vừa đặt đến khi Sales xác nhận sau tạm ứng. [Spec WF-01](../../../src/tests/cypress/e2e/flows/wf-01-order-to-test-request/order-to-test-request.cy.js)
6. **Xác nhận hệ thống.** Khi Sales xác nhận đơn, hệ thống gọi xác nhận yêu cầu. Khách mua nợ đủ điều kiện vào On credit. Đơn portal còn nợ và bị giữ theo Q3 có thể dừng ở Confirmed. [Trạng thái yêu cầu](../../../src/core/modules/sol_commerce/models/orders/test_request.py)
7. **Tạo yêu cầu độc lập.** Khi có E-commerce, Q4 yêu cầu tạo từ đơn. Phép đọc quyền trên demo vẫn cho phép Sales, Head of Sales và Sample Delivery Staff tạo ở mức model. [#485](https://github.com/SoltuneMontepre/medilab/issues/485) theo dõi việc chuyển dữ liệu và quyền. Laboratory cài riêng vẫn cần tạo tay.
8. **Không tạm ứng.** Lúc gửi mới kiểm vai trò người gửi; cờ mua nợ của khách được xét lúc xác nhận. Q5 yêu cầu từ chối ngay lúc gửi cho khách không được mua nợ. [Kiểm tra gửi báo giá](../../../src/core/modules/sol_commerce/models/orders/sale_order_advance.py)
9. **Menu E-commerce.** Trên demo, kế toán thấy Invoices, Payments và Reconciliation; Head of Sales thấy Customer sales terms. Sales không thấy app để vào Prices, nên Q6 mới đạt một phần. Phép đọc menu chưa kiểm giao diện bằng trình duyệt.

## Chạy tay

Đăng nhập vào địa chỉ của bản demo local bằng mật khẩu demo. Mỗi tài khoản dùng một browser profile hoặc cửa sổ ẩn danh riêng:

| Tài khoản | Vai trò |
| --- | --- |
| `demo.customer` | Khách hàng của Công ty TNHH Nước Uống Sạch, trên portal |
| `demo.sales` | Nhân viên kinh doanh Nguyen Thi Thu; giao diện tiếng Việt |
| `demo.accountant` | Kế toán |
| `demo.head_of_sales` | Trưởng phòng kinh doanh |
| `demo.sample_delivery_staff` | Nhân viên giao nhận mẫu; chỉ xem yêu cầu thử nghiệm, không tạo hay xác nhận |
| `demo.administrator` | Quản trị viên, chạy tác vụ định kỳ ở E2 |

Ghi Đạt, Không đạt hoặc Bị chặn vào cột Kết quả; ghi vào cột Ghi chú điểm khác biệt và tên các bản ghi. Khi một bước kiểm tiêu chí của một tính năng, đối chiếu với text tiêu chí trong [danh sách tính năng](../feature-list/readme.md), là text của BM04 v1.1, không đối chiếu với checklist của issue [#152](https://github.com/SoltuneMontepre/medilab/issues/152).

### Main path

Dùng cùng một mã đơn từ portal đến WF-02. Mẫu nước đóng chai thử Lead (Pb) tại phòng thí nghiệm. Mẫu bắp cải thử Chlorpyrifos có thể tiếp tục sang WF-05. Chọn chuyển khoản và tạm ứng 30% để kiểm nhánh A4 và quyết định Q3 khi 70% còn phải thu. DS-01a trong BM04 dùng PayOS và tạm ứng toàn bộ, cần ghi riêng khi chạy đúng kịch bản đó. Nếu bước duyệt vượt ngưỡng bị chặn, ghi kết quả cho riêng bước đó.

| Bước | Tài khoản | Thao tác | Kết quả mong đợi |
| ---: | --- | --- | --- |
| 1 | demo.customer | Mở `/catalog`; nếu giỏ còn dòng cũ thì xóa trước. Thêm Lead (Pb) và Chlorpyrifos vào giỏ, rồi trong giỏ chọn Bottled water cho Lead (Pb) và Cabbage cho Chlorpyrifos. | Mỗi dòng tự điền cách thử mặc định, hiện bằng tên phương pháp thử; không nêu tên thầu phụ nào. Cách thử mặc định của cả hai là cách thử tại chỗ. |
| 2 | demo.customer | Gửi giỏ hàng. | Hiện "Order submitted" kèm số đơn, đơn nằm trong hàng đợi của kinh doanh. |
| 3 | demo.sales | Mở `/odoo/unclaimed-orders`, tìm đơn và nhận đơn. | Đơn rời hàng đợi; Nguyen Thi Thu là người nhận đơn. |
| 4 | demo.sales | Mở đơn và rà bước **Confirm ways and expected samples** trên sơ đồ. Xem cách thử của từng dòng cùng số mẫu, loại chai/lọ và lượng cần lấy. | Lead (Pb) ứng với nước đóng chai, Chlorpyrifos ứng với bắp cải. Nhu cầu mẫu tính theo phương pháp đã chọn. Sales rà các dòng trước khi gửi báo giá. Nút **Confirm order** dùng ở bước 11. |
| 5 | demo.sales | Mở Send quotation, kiểm giá và chiết khấu. Nếu báo giá vượt ngưỡng thì đối chiếu bước duyệt Q1. | Quy tắc Sales cho chiết khấu phần trăm. Ghi nhận nếu hộp thoại còn cho chiết khấu số tiền cố định hoặc gửi vượt ngưỡng khi chưa được duyệt. |
| 6 | demo.sales | Trong hộp thoại, chọn chuyển khoản và tạm ứng 30%, điền hạn thanh toán, gửi báo giá. | Mỗi dòng gắn đúng mẫu. Có một yêu cầu tạm ứng đang mở, chưa có hóa đơn từ việc gửi báo giá. Email báo khách vào hàng đợi. |
| 7 | demo.customer | Mở đơn và báo giá trên portal. | Hiện các dòng, chiết khấu, VAT, nhu cầu lấy mẫu dự kiến, ngày khách yêu cầu và ngày hẹn trả kết quả; không có tên thầu phụ và không có hạn nội bộ. |
| 8 | demo.customer | Mở yêu cầu thanh toán trên portal, xem thông tin chuyển khoản và số tiền 30%. Trong kịch bản A4, Sales là người ghi nhận khoản thu. | Khách xác định được số tiền và nội dung chuyển khoản cho đúng đơn. |
| 9 | demo.sales | Dùng Record payment trên chính đơn đó, ghi một khoản chuyển khoản bằng 30%, ngày nhận và tham chiếu. | Khoản tiền chờ kế toán xác minh; tạm ứng chưa được tính đủ và chưa có hóa đơn cho khoản chờ. |
| 10 | demo.accountant | Mở khoản thu chờ xác minh và xác nhận. | Yêu cầu tạm ứng được thanh toán đủ, hóa đơn của khoản đã xác minh được ghi sổ; báo giá được chấp nhận. |
| 11 | demo.sales | Xác nhận cùng đơn đó và giữ 70% còn phải thu. | Theo Q2/Q3, có yêu cầu thanh toán số dư đang mở và yêu cầu thử nghiệm ở Paid với hai mẫu. Nếu ở Confirmed, ghi trạng thái và điều khoản số dư. |
| 12 | demo.sample_delivery_staff | Kiểm Q4 tại điểm bàn giao sang WF-02. Mở `/odoo/test-requests` và xem yêu cầu hệ thống đã xác nhận. | Danh sách không có nút New. Yêu cầu đã ở trạng thái Paid và form không có nút Confirm. |
| 13 | demo.sales | Sửa giá của một dòng của đơn rồi lưu. | Bị từ chối: nội dung chỉ đổi qua báo giá sửa đổi. |
| 14 | demo.sales | Kiểm Start sample collection trên đơn còn nợ 70%. | Theo Q3, nút cho phép lập lịch lấy mẫu. Ghi kết quả và mã đơn để WF-02 tiếp tục. |

**Lượt @Browser ngày 27-11-2026 · Đơn S00012 · Dừng ở bước 11.** Claude chạy trên demo local cổng 8069, checkout `main` `20990261` (E-commerce 20.0.1.24.0, Laboratory 20.0.1.58.0), mỗi vai một host riêng. Mỗi lần bấm có ảnh trước, với khung đỏ quanh nút, và ảnh sau. **PO xác nhận:** ☐ Chờ duyệt.

| Bước | Kết quả | Ghi chú | Ảnh |
| ---: | --- | --- | --- |
| 1 | **Đạt theo tài liệu hiện tại** | Giỏ chỉ có chỉ tiêu, giá và số lượng: Lead (Pb) 280.000 ₫, Chlorpyrifos 600.000 ₫, tổng trước VAT 880.000 ₫, "Results within 3 working days". Giỏ không hỏi loại mẫu hay cách thử, đúng rule Items only của [Customer](../../functional/ecommerce_module/features/customer.md). Thao tác chọn loại mẫu trong giỏ ở bảng trên không còn áp dụng. | [Xóa dòng cũ](evidence/2026-11-27-browser/WF01-01a-xoa-dong-cu-trong-gio.jpg) · [Thêm Lead](evidence/2026-11-27-browser/WF01-01b-them-lead.jpg) · [Thêm Chlorpyrifos](evidence/2026-11-27-browser/WF01-01c-them-chlorpyrifos.jpg) · [Giỏ](evidence/2026-11-27-browser/WF01-01d-gio-hai-chi-tieu.jpg) |
| 2 | **Đạt** | Portal báo "Your order S00012 is in the sales queue". | [Nút Submit](evidence/2026-11-27-browser/WF01-02a-nut-gui-gio.jpg) · [Sau gửi](evidence/2026-11-27-browser/WF01-02b-da-gui-S00012.jpg) |
| 3 | **Đạt** | Nhận đúng dòng S00012; chuyên viên sales là Nguyen Thi Thu. | [Nút nhận](evidence/2026-11-27-browser/WF01-03a-nut-nhan-phu-trach.jpg) · [Sau nhận](evidence/2026-11-27-browser/WF01-03b-da-nhan-thieu-ngay-lay-mau.jpg) |
| 4 | **Đạt** | Hệ thống điền sẵn Nước đóng chai với TCVN 7602:2007 (1 mẫu, chai nhựa PE 500 mL) và Bắp cải với EN 15662:2018 (0 mẫu dự kiến). Ngày lấy mẫu dự kiến là trường bắt buộc; nhập 30-11-2026 thì ngày trả kết quả dự kiến là 03-12-2026. | [Hai dòng](evidence/2026-11-27-browser/WF01-04a-hai-dong-cach-thu.jpg) · [Đã điền ngày](evidence/2026-11-27-browser/WF01-04b-da-dien-ngay-lay-mau.jpg) |
| 5 | **Không đạt về lựa chọn chiết khấu** | Hộp thoại vẫn cho chọn Số tiền cố định bên cạnh Phần trăm. Giữ 0%. Chưa kiểm duyệt vượt ngưỡng. | [Nút Gửi báo giá](evidence/2026-11-27-browser/WF01-05a-nut-gui-bao-gia.jpg) · [Hộp thoại](evidence/2026-11-27-browser/WF01-05b-hop-thoai-bao-gia.jpg) · [Hai kiểu chiết khấu](evidence/2026-11-27-browser/WF01-05c-chiet-khau-co-so-tien-co-dinh.jpg) |
| 6 | **Đạt** | Chuyển khoản, tạm ứng 30%, số dư Trước khi thu mẫu. Báo giá 0038 26/BG-VTT; một yêu cầu tạm ứng mở 290.400 ₫; chưa có hóa đơn; email "Quotation S00012 is ready" gửi Phạm Thị Hoa nằm trong hàng đợi (outgoing). | [Phương thức](evidence/2026-11-27-browser/WF01-06a-chon-phuong-thuc.jpg) · [Nút gửi](evidence/2026-11-27-browser/WF01-06b-nut-gui-chuyen-khoan-30.jpg) · [Sau gửi](evidence/2026-11-27-browser/WF01-06c-bao-gia-da-gui.jpg) |
| 7 | **Đạt một phần** | Portal có hai dòng với loại mẫu và phương pháp, tổng gồm VAT 968.000 ₫, nhu cầu lấy mẫu, ngày lấy mẫu 30-11 và ngày trả dự kiến 03-12. Không có tên thầu phụ hay hạn nội bộ. Không có dòng VAT riêng; giỏ không nhập ngày khách yêu cầu nên trang không hiện ngày đó. | [Đơn](evidence/2026-11-27-browser/WF01-07a-portal-don.jpg) · [Nút View quotation](evidence/2026-11-27-browser/WF01-07b-nut-xem-bao-gia.jpg) · [Báo giá](evidence/2026-11-27-browser/WF01-07c-portal-bao-gia.jpg) |
| 8 | **Đạt một phần** | Requested amount và Still needed đều 290.400 ₫. Bank transfer mở ô thời điểm nhận và Bank reference; không có số tài khoản hay nội dung chuyển khoản điền sẵn. Không bấm Report bank transfer. | [Nút Bank transfer](evidence/2026-11-27-browser/WF01-08a-nut-bank-transfer.jpg) · [Sau khi mở](evidence/2026-11-27-browser/WF01-08b-huong-dan-chuyen-khoan.jpg) |
| 9 | **Đạt** | Sales ghi 290.400 ₫, tham chiếu WF01-S00012-30. Yêu cầu vẫn Mở, Đã xác nhận 0 ₫, Chờ xác nhận 290.400 ₫, trạng thái Chờ kế toán xác nhận. | [Nút trên đơn](evidence/2026-11-27-browser/WF01-09a-nut-ghi-nhan-thanh-toan.jpg) · [Nút trong hộp thoại](evidence/2026-11-27-browser/WF01-09b-nut-ghi-nhan-trong-hop-thoai.jpg) · [Sau ghi](evidence/2026-11-27-browser/WF01-09c-cho-ke-toan-xac-nhan.jpg) |
| 10 | **Đạt** | Kế toán bấm Confirm; phiếu PBNK1/2026/00071 chuyển Draft → Reconciled, có một hóa đơn; đơn hiện Đã tạm ứng. | [Nút Confirm](evidence/2026-11-27-browser/WF01-10a-nut-confirm-ke-toan.jpg) · [Đã đối soát](evidence/2026-11-27-browser/WF01-10b-phieu-da-doi-soat.jpg) |
| 11 | **Không đạt Q2/Q3** | Sales xác nhận đơn; hệ thống tạo YC.26.11.0051 và yêu cầu số dư mở 677.600 ₫, nhưng yêu cầu thử nghiệm dừng ở Confirmed. Đơn hiện "Chờ thanh toán trước lấy mẫu" và không có nút Bắt đầu thu mẫu. Bản sửa `b66b0d97` (cho thu mẫu sau khi tạm ứng được xác minh) chưa có trên `main`. Dừng lượt chạy tại đây; chưa chạy bước 12 đến 14. | [Nút xác nhận](evidence/2026-11-27-browser/WF01-11a-nut-xac-nhan-don.jpg) · [Sau xác nhận](evidence/2026-11-27-browser/WF01-11b-sau-xac-nhan-cho-thanh-toan.jpg) |

**Chạy tiếp cùng ngày trên bản sửa.** Checkout chuyển sang commit `b9f6259f` của [#705](https://github.com/SoltuneMontepre/medilab/pull/705) (E-commerce 20.0.1.25.0, Laboratory 20.0.1.59.0), demo được nâng cấp và migration của bản sửa được chạy cho các đơn đang chờ. CI của #705 lúc đó còn hai test fail.

| Bước | Kết quả | Ghi chú | Ảnh |
| ---: | --- | --- | --- |
| 11 | **Đạt trên bản sửa** | Sau migration, YC.26.11.0051 ở Paid trong khi yêu cầu số dư 677.600 ₫ vẫn mở. Đơn hiện "Chờ lấy mẫu". | [Đơn sau bản sửa](evidence/2026-11-27-browser/WF01-14a-nut-bat-dau-thu-mau-sau-ban-sua.jpg) |
| 12 | **Không đạt một phần** | Danh sách Test Requests của nhân viên giao nhận mẫu vẫn có nút New. YC.26.11.0051 ở Paid, form không có nút Confirm. | [Đổi sang tài khoản giao nhận](evidence/2026-11-27-browser/DOI-TK-03-nhan-vien-giao-nhan-mau.jpg) · [Danh sách](evidence/2026-11-27-browser/WF02-01a-danh-sach-yeu-cau-Paid.jpg) |
| 13 | Chưa chạy lại | | |
| 14 | **Đạt trên bản sửa** | Đơn có nút Bắt đầu thu mẫu; hộp thoại mở với lịch hẹn 8:00 30-11 và địa chỉ của khách. Đóng bằng Bỏ qua, không tạo nhiệm vụ. | [Nút](evidence/2026-11-27-browser/WF01-14a-nut-bat-dau-thu-mau-sau-ban-sua.jpg) · [Hộp thoại](evidence/2026-11-27-browser/WF01-14b-hop-thoai-thu-mau.jpg) |

Trong lượt này, form bật hộp thoại "Oops! Something went wrong" nhiều lần khi trang đang tải: console báo `TypeError: Cannot read properties of undefined (reading 'activeFields')` tại `FormController.beforeVisibilityChange`. Lỗi không lặp lại sau khi form tải xong. [Ảnh](evidence/2026-11-27-browser/LOI-hop-thoai-Oops-khi-mo-form.jpg)


### E1 Báo giá bị từ chối

Bắt đầu bằng một đơn mới cho Công ty TNHH Nước Uống Sạch, Lead (Pb) trên nước đóng chai, do demo.sales gửi báo giá kèm tạm ứng chuyển khoản như bước 1 đến 6 của main path.

| Bước | Tài khoản | Thao tác | Kết quả mong đợi | Kết quả | Ghi chú |
| ---: | --- | --- | --- | --- | --- |
| 1 | demo.customer | Mở báo giá và từ chối kèm lý do. | Báo giá hiện đã bị từ chối, kèm lý do; yêu cầu tạm ứng chưa thu bị thay thế (Superseded). | | Đơn: |
| 2 | demo.sales | Mở đơn. | Nhân viên kinh doanh được báo việc từ chối và thấy lý do. | | |
| 3 | demo.sales | Tạo phiên bản sửa đổi, đổi chiết khấu và gửi phiên bản mới. | Phiên bản 2 được gửi; phiên bản 1 bị thay thế và chỉ đọc. | | |
| 4 | demo.sales | Thử gửi phiên bản 1 từ tab các phiên bản. | Bị từ chối. | | |
| 5 | demo.customer | Mở báo giá. | Khách thấy danh sách phiên bản và phiên bản 2. | | |
| 6 | demo.customer, demo.accountant | Khách trả tạm ứng của phiên bản 2 bằng chuyển khoản; kế toán xác nhận. | Phiên bản 2 được chấp nhận; phiên bản 1 vẫn ở trạng thái bị thay thế. | | |

### E2 Báo giá quá hạn

Bắt đầu bằng một đơn mới như E1, báo giá đã được gửi.

| Bước | Tài khoản | Thao tác | Kết quả mong đợi | Kết quả | Ghi chú |
| ---: | --- | --- | --- | --- | --- |
| 1 | demo.sales | Đặt hạn thanh toán là hôm qua rồi lưu. | Lưu được; nếu không cho chọn ngày trong quá khứ thì ghi lại và chờ một hạn thật sự trôi qua. | | Đơn: |
| 2 | demo.administrator, bật developer mode | Vào Settings, Technical, Scheduled Actions, mở tác vụ Flag expired quotations và bấm Run Manually. | Báo giá của đơn bị đánh dấu hết hạn; đơn không bị hủy. | | |
| 3 | demo.sales | Đặt hạn thanh toán vào tháng sau rồi lưu. | Cờ hết hạn được gỡ; yêu cầu tạm ứng có hạn thanh toán mới. | | |
| 4 | demo.customer, demo.accountant | Khách trả tạm ứng bằng chuyển khoản; kế toán xác nhận. | Báo giá được chấp nhận trong hạn đã gia hạn. | | |

### E3 Báo giá bị Trưởng phòng kinh doanh từ chối

Bị chặn: ngưỡng duyệt báo giá và chốt chặn khi gửi chưa được xây (phát hiện 1). Lượt chạy chờ [#414](https://github.com/SoltuneMontepre/medilab/issues/414).

## Tài liệu liên quan

- [Kiểm chứng luồng chính](readme.md)
- [Business flows](../../functional/business-flows.md#wf-01-order-to-confirmed-test-request)
- [Sales](../../functional/ecommerce_module/features/sales.md)
- [Customer](../../functional/ecommerce_module/features/customer.md)
- [Accountant](../../functional/ecommerce_module/features/accountant.md)
