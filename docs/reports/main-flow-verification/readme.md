# Kiểm chứng luồng chính

Kiểm chứng sáu luồng từ đơn hàng đến giao phiếu kết quả, đối chiếu yêu cầu nghiệp vụ với BM04, browser test và kết quả chạy tay.

## Phạm vi

- Luồng: WF-01 đến WF-06 trong [Business flows](../../functional/business-flows.md). Các luồng phụ SF-01 đến SF-11 không thuộc đợt kiểm chứng này.
- PO chạy tay 6 main path và 24 exception. Kế hoạch dùng assertion Cypress để đối chiếu 29 alternative path. PO có thể chạy tay thêm một nhánh khi bằng chứng còn thiếu hoặc khi cần xem thao tác trên UI. Riêng WF-01-A4 nằm ngay trong lượt chạy tay chính trên local.
- Đối chiếu: mọi path của sáu luồng, tổng cộng 59 path, với browser test và [BM04 v1.1](../BM04_hoang/SWP490_GFA26SE153_R2_Commitment_v1.1.pdf).
- Mỗi luồng chịu trách nhiệm kiểm các tính năng ghi tên luồng đó ở cột Workflow trong [danh sách tính năng](../feature-list/readme.md). F-44 (khóa tài liệu), F-51 (audit trail) và F-52 (tác vụ định kỳ) thuộc nhóm `Every flow`.
- Phạm vi chạy tay đã chốt là giao diện web. Riêng bước ký WF-02 có thể dùng Medilab Mobile trên điện thoại hoặc emulator. Khi chỉ có web, ghi **Bị chặn** cho bước ký. Độ phủ còn lại của Mobile, Medilab Sync và ONLYOFFICE được đối chiếu qua spec.

## Nguồn chuẩn

Khi hai nguồn mâu thuẫn, nguồn đứng trên là chuẩn. Mâu thuẫn có dính tới các mức 1 đến 4 được đưa cho product owner quyết và ghi ở mục [Quyết định](#quyết-định).

1. Quyết định của product owner.
2. [Proposal capstone](../proposal/FA26SE294_DESIGN_AND_DEVELOPMENT_OF_A_LABORATORY_I_hoangnt2.docx).
3. Hành vi nghiệp vụ: [Business flows](../../functional/business-flows.md), tài liệu tính năng theo actor của từng phân hệ trong [Functional](../../functional/index.md) và [Business rules](../../business/readme.md). Luồng và tính năng mâu thuẫn nhau thì đưa product owner quyết.
4. BM04 v1.1 và [danh sách tính năng](../feature-list/readme.md), nơi định nghĩa F-xx và ID test case `TC-Fnn-01` đến `-03`. Chúng chỉ làm chuẩn cho phạm vi cam kết, flow sở hữu tính năng và tiêu chí đạt, không làm chuẩn cho hành vi.
5. [Specs](../../specs/readme.md).
6. Tài liệu phái sinh: [activity diagram](../activity-diagram/readme.md), [use case diagram](../use-case-diagram/readme.md) và [WF-03 test plan](../wf-03-test-plan.md). Chúng phải khớp với mức 3.
7. [Bố cục browser test](../../../src/tests/cypress/e2e/README.md), tiêu đề test và spec. Đây là thứ được kiểm, không bao giờ là chuẩn.

## Phương pháp

Đọc cột **Features** trong Business flows để biết luồng sở hữu tính năng. Ví dụ WF-01 dùng giá để lập báo giá, còn F-02 (thiết lập giá) thuộc SF-08. F-01, F-21 và F-22 cũng thuộc SF-08. F-03 thuộc SF-09. Bảng Markdown là nguồn để [sinh workbook](../feature-list/feature_list.py) sau khi kiểm mapping với Business flows. Workbook dùng để đối chiếu khi nộp BM04. [Danh sách tính năng](../feature-list/readme.md)

Giữ nguyên ID path đã cấp. Khi xóa một path, để trống số đó cho cả tài liệu lẫn test. Chẳng hạn, sau khi bỏ WF-02-A2, đường bàn giao cho hai phòng ban vẫn là WF-02-A3. Quy tắc này đã được PO chốt cho đợt đồng bộ. Ở `899b6e7d`, [quy ước tài liệu](../../conventions/documentation.md#document-format) mới ghi rõ tính cố định của ID story và feature.

Mỗi luồng có một file, mỗi path trong tài liệu là một dòng:

| Cột        | Nội dung                                                                    |
| ---------- | --------------------------------------------------------------------------- |
| Path       | ID path và tóm tắt lấy từ Business flows                                    |
| Tài liệu   | Điều path yêu cầu, kèm acceptance criteria                                  |
| BM04       | Demo scenario (`DS-…`) và ID test case (`TC-F…`) của path                   |
| Browser test | Tiêu đề test, spec và kết quả                                             |
| Kết luận   | Browser test có kiểm đúng điều tài liệu yêu cầu không                       |
| Chạy tay   | Kết quả chạy tay, cho main path và các exception                            |

| Kết luận | Nghĩa                                                                                     |
| -------- | ----------------------------------------------------------------------------------------- |
| Covered  | Test kiểm đúng hành vi đã duyệt của path.                                                 |
| Partial  | Test kiểm một phần; ghi chú nêu phần còn thiếu.                                           |
| Missing  | Không test nào kiểm path.                                                                 |
| Drift    | Test mang một ID path mà tài liệu không định nghĩa, hoặc ID đó nay chỉ một path khác.     |
| Wrong    | Test khẳng định một hành vi mà tài liệu không yêu cầu.                                    |

Main path chạy bằng một đơn hàng có hai mẫu, đi liền từ WF-01 đến WF-06. Một mẫu được phòng thí nghiệm tự thử qua WF-03 và WF-04, mẫu còn lại gửi thầu phụ qua WF-05, và cả hai cùng vào phiếu kết quả của WF-06. Mỗi luồng tiếp tục đơn đó từ chỗ luồng trước dừng lại. Một exception bắt đầu từ trạng thái luồng của nó nêu và chạy trên dữ liệu riêng.

Mỗi luồng đi qua ba bước:

1. Đối chiếu từng path và tiêu chí tính năng. Khi lấy kết quả Cypress cho một luồng, chạy đủ các spec trong [bố cục browser test](../../../src/tests/cypress/e2e/README.md), gồm cả spec dùng chung. Ví dụ, `task test:e2e SPEC=cypress/e2e/flows/wf-01-order-to-test-request/*.cy.js` chọn cả bốn spec của WF-01. `GREP=TC-WF01` chỉ chọn các tiêu đề mang tiền tố đó và bỏ các ca `TC-F…`.
2. PO chạy tay trên cùng phiên bản code và demo dùng để đối chiếu Cypress, bằng bộ bản ghi riêng. Ghi kết quả, mã bản ghi và bước đầu tiên có sai lệch. Khi đến WF-06, đối lại hai mã mẫu trên phiếu với mã đã ghi khi nhận mẫu ở WF-02.
3. Review lỗi và quyết định của luồng, theo hai mục bên dưới.

Khi cần so một thao tác với lượt chạy tay, dùng Cypress App ở viewport 1440 × 900. Pin dòng `step()` để xem màn hình đầu bước. Watch mode đánh khung cam phần tử sắp thao tác, mặc định 700 ms. Main path đi qua menu, danh sách và nút trên màn hình. Ghi riêng bước do helper dựng sẵn bản ghi hoặc gửi RPC, nhất là thanh toán ở WF-01 và ký biên bản ở WF-02. [Hướng dẫn xem từng bước](../../workflows/cypress-tap.md#follow-a-test-step-by-step) · [PR #608](https://github.com/SoltuneMontepre/medilab/pull/608)

## Môi trường

Các điều kiện dưới đây là kế hoạch chạy tay. Ghi cấu hình thực tế khi bắt đầu mỗi lượt.

- Kế hoạch dùng worktree và stack demo riêng cho đợt chạy, với các phân hệ và demo data đã nâng cấp theo commit cần kiểm. Ghi commit, địa chỉ theo `MEDILAB_ODOO_PORT` và cấu hình tích hợp trước khi chạy.
- Mỗi vai trò đăng nhập bằng `demo.<role>` với mật khẩu demo, trong một browser profile hoặc cửa sổ ẩn danh riêng; khách hàng đăng nhập vào portal.
- Trên demo local, chạy nhánh chuyển khoản WF-01-A4. Kết quả màn hình chờ PayOS không chứng minh giao dịch online đã được xác minh.
- Ghi rõ trạng thái cấu hình Viettel Sign khi chạy WF-06. Kịch bản yêu cầu ký số cần chữ ký thành công trước khi phát hành. Nếu thiếu sandbox, đánh dấu bước ký Bị chặn. [Digital signing](../../specs/digital-signing.md#sandbox)
- Email: không có mail server gửi đi; email đã gửi được đọc trong hàng đợi email của Odoo, ở Settings, Technical, Emails khi bật developer mode.
- Theo kế hoạch, sau khi cả sáu luồng đạt trên local, chạy main path trên production bằng một đơn mới. Kiểm cấu hình PayOS và Viettel Sign trước lượt đó; ghi riêng bước thực hiện bằng sandbox, bằng chuyển khoản và bước còn bị chặn.

## Tiêu chí đạt

Một luồng đạt khi:

- main path chạy tay đạt;
- mọi exception chạy tay đạt, hoặc ít nhất 80% đạt và product owner đã chấp nhận một issue cho từng exception còn lại;
- ít nhất 95% browser test của luồng đạt;
- không còn lỗi Critical hay High nào của luồng đang mở.

Kết luận Missing hay Drift không ngăn luồng đạt, nhưng path nào cũng phải có kết luận. Lỗi đã sửa được kiểm lại bằng cách chạy lại path đó bằng tay và bằng browser test.

Đợt kiểm chứng hoàn tất khi sáu luồng đạt, main path đạt trên production và product owner đã nhận danh sách [thay đổi cho BM04](#thay-đổi-cho-bm04). Khi kết luận cho hội đồng, BM04 v1.1 còn yêu cầu đạt 100% các test main path của 25 tính năng bắt buộc. Cam kết ở mục 8 là 159/162 test case chạy tự động trong CI, gồm nhiều loại kiểm thử. Cần đối chiếu với kết quả chạy theo từng ca để xác nhận con số đó. [BM04 v1.1](../BM04_hoang/SWP490_GFA26SE153_R2_Commitment_v1.1.pdf)

## Lỗi

| Loại                                                                                         | Ghi nhận thành                                               |
| -------------------------------------------------------------------------------------------- | ------------------------------------------------------------ |
| Lỗi sản phẩm                                                                                 | GitHub bug issue, kèm mức độ ([Reporting a bug](../../workflows/reporting-bug.md)) |
| Lỗi test: test fail ở chỗ lẽ ra phải đạt, hoặc đạt mà không kiểm đúng điều tài liệu yêu cầu | GitHub issue riêng                                           |
| Yêu cầu còn thiếu hoặc chưa rõ                                                               | Câu hỏi trong `questions/<topic>.md`                         |

Issue chỉ được tạo sau khi product owner đã review danh sách của luồng.

## Quyết định

Quyết định của product owner được gom theo luồng. Hết mỗi luồng, một pull request áp dụng chúng ở mọi nơi path hay rule bị đổi có xuất hiện:

1. Business flows: phần chữ và sơ đồ.
2. Tài liệu tính năng theo actor.
3. Danh sách tính năng, và workbook do `feature_list.py` sinh ra từ đó.
4. Các trang `.drawio` của activity diagram, cùng SVG, PDF, zip và website build từ đó.
5. Bố cục browser test, tiêu đề test và spec.
6. WF-03 test plan, cho WF-03 và SF-10.
7. Các câu hỏi đã được trả lời trong `questions/<topic>.md`.
8. Các GitHub issue có ID test case trong mô tả.
9. Báo cáo này.

Các đề xuất sửa BM04 được ghi ở mục [Thay đổi cho BM04](#thay-đổi-cho-bm04).

## Các luồng

| Luồng                                       | Path | Lượt chạy tay | Trạng thái  |
| ------------------------------------------- | ---: | ------------: | ----------- |
| [WF-01 Order to confirmed test request](wf-01-order-to-test-request.md) | 9 | 4 | Đã chạy tay main path ngày 27-11-2026 trên S00012: dừng ở bước 11, rồi chạy tiếp trên bản sửa #705; các exception chạy tay còn chờ nghiệm thu. |
| [WF-02 Sample reception and handover](wf-02-sample-reception.md) | 8 | 6 | Đã chạy tay đủ 10 bước main path ngày 27-11-2026 trên S00012, ký biên bản trên Medilab Mobile; các exception chạy tay còn chờ nghiệm thu. |
| [WF-03 Testing assignment and scheduling](wf-03-testing-scheduling.md) | 6 | 3 | Đã chạy tay main path ngày 27-11-2026; chưa lập bảng đối chiếu path và chưa chạy exception. |
| [WF-04 Result entry and approval](wf-04-result-approval.md) | 17 | 7 | Đã chạy tay main path ngày 28-11-2026, không gồm phần tệp; chưa lập bảng đối chiếu path và chưa chạy exception. |
| [WF-05 Outsourced testing](wf-05-outsourced-testing.md) | 8 | 5 | Chạy tay ngày 28-11-2026: main path tới bước 3, rồi nhánh A2 tới khi kết quả được duyệt; bước thầu phụ trên portal bị chặn vì demo data thiếu tài khoản. |
| [WF-06 Report signing, release and delivery](wf-06-report-release.md) | 11 | 5 | Đã chạy tay hết main path ngày 28-11-2026, sau bản sửa gateway (#719) và sau khi đơn thanh toán đủ; chưa lập bảng đối chiếu path và chưa chạy exception. |
| Tổng | 59 | 30 | Lượt chạy tay theo kế hoạch gồm main path và các exception. |

## ID path trong tiêu đề test

Đếm các ID xuất hiện trong tiêu đề `it(…)` của toàn bộ browser spec ở `899b6e7d`, kể cả spec của luồng khác. Một tiêu đề khớp ID vẫn có thể kiểm sai hành vi. Chẳng hạn, TC-WF01-A4 đang kiểm việc sửa báo giá sau khi khách từ chối, thuộc E1.

| Luồng | ID của path vắng trong tiêu đề | ID trong tiêu đề mà Business flows không định nghĩa |
| ----- | -------------------------------- | ------------------------------------------------ |
| WF-01 | E1, E2, E3 | A6 |
| WF-02 | không có                         | A4, A5, E6, E7                                   |
| WF-03 | không có | không có |
| WF-04 | A3, A5, A8, E2                   | không có                                         |
| WF-05 | không có | không có |
| WF-06 | A4, A6, E3                       | M2, T                                            |

WF-03 đã có tiêu đề TC-WF03-A3 cho ca làm thêm. WF-05 đã đồng bộ ID path trong [PR #659](https://github.com/SoltuneMontepre/medilab/pull/659). Các kết quả đếm này chưa xác nhận sáu luồng đạt.

## ID test case của BM04 trong tiêu đề test

Mỗi tính năng bắt buộc của BM04 v1.1 có ba ID, từ `TC-Fnn-01` đến `TC-Fnn-03`. Mỗi ID trong tiêu đề Cypress chỉ được đếm một lần, theo luồng sở hữu tính năng, kể cả khi test nằm ở thư mục khác. Ở mốc đối chiếu có **37/75 ID** trong tiêu đề. Chỉ gắn cả hai ID khi assertion của path kiểm trọn tiêu chí tính năng, theo thứ tự path rồi feature, như `TC-SF08-E2 TC-F01-03`. Nếu mới kiểm một phần, ghi rõ phần còn thiếu. [Danh sách tính năng](../feature-list/readme.md) · [Quy ước đặt tên test](../../../src/tests/cypress/e2e/README.md)

| Luồng | ID có trong tiêu đề | Không có trong tiêu đề nào                                                                                                               |
| ----- | ------------------: | ---------------------------------------------------------------------------------------------------------------------------------------- |
| WF-01 | 9 trên 15 | TC-F04-01, TC-F05-01, TC-F09-01, TC-F09-02, TC-F09-03, TC-F10-03 |
| WF-02 |            5 trên 12 | TC-F15-01, TC-F16-03, TC-F17-01, TC-F17-03, TC-F18-01, TC-F18-02, TC-F18-03                                                              |
| WF-03 |             5 trên 9 | TC-F23-01, TC-F23-02, TC-F24-01, TC-F25-01                                                                                               |
| WF-04 | 11 trên 24 | TC-F32-01, TC-F34-01, TC-F34-03, TC-F35-01, TC-F35-02, TC-F35-03, TC-F36-01, TC-F36-02, TC-F53-01, TC-F54-01, TC-F54-02, TC-F57-01, TC-F57-03 |
| WF-05 | 4 trên 6 | TC-F40-01, TC-F40-02 |
| WF-06 |             3 trên 9 | TC-F43-01, TC-F45-01, TC-F45-02, TC-F47-01, TC-F47-02, TC-F47-03                                                                         |

## Thay đổi cho BM04

- Bảy exception trong tài liệu chưa có demo scenario nào: WF-02-E3, WF-02-E4, WF-02-E5, WF-05-E3, WF-05-E4, WF-06-E3 và WF-06-E4.
- TC-F09-01: gửi báo giá tạo yêu cầu thanh toán; hóa đơn của khoản thu được lập khi khoản đó được xác minh.
- TC-F10-01: báo giá do Trưởng phòng kinh doanh soạn không cần duyệt, kể cả khi vượt ngưỡng.
- TC-F10-02: phần còn lại sau tạm ứng không còn phải trả trước khi thử nghiệm; nó được thu ở SF-01 và không chặn bước nào của yêu cầu thử nghiệm.
- TC-F15-01 và TC-F15-02: ghi rõ hai cấu hình. Với E-commerce, yêu cầu đến từ đơn đã xác nhận. Laboratory cài riêng cho tạo trực tiếp, và khi xác nhận thì yêu cầu sang Paid ngay. TC-F15-02 vẫn giữ quy tắc cấp mã PTN theo tháng.

## Tài liệu liên quan

- [Business flows](../../functional/business-flows.md)
- [Testing](../../conventions/testing.md)
- [Bố cục browser test](../../../src/tests/cypress/e2e/README.md)
- [WF-03 test plan](../wf-03-test-plan.md)
- [Review 2 commitment (BM04)](../BM04_hoang/SWP490_GFA26SE153_R2_Commitment_v1.1.pdf)
- [Danh sách tính năng](../feature-list/readme.md)
- [Reports](../readme.md)
