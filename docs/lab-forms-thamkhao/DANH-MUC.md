# Lab Forms — Danh mục biểu mẫu

Thư mục gom mọi tài liệu, biên bản, phiếu, tem và kết quả liên quan tới phòng thử nghiệm, chia ba nhóm:

- `goc/` — biểu mẫu gốc do phòng thử nghiệm cung cấp, giữ nguyên tên file.
- `tham-khao/` — hồ sơ năng lực và hướng dẫn lấy mẫu, không phải biểu mẫu.
- `he-thong/` — bản sao template `.docx` và QWeb `.xml` của các addon `tpc_*` thuộc hệ thống trước MediLab.
  Template MediLab đang in nằm trong `src/core/modules/`, liệt kê ở cuối tài liệu này.

## Biểu mẫu gốc (`goc/`)

| File | Nội dung | Tương ứng trong hệ thống |
| --- | --- | --- |
| [BM.7.1.1-PHIEU-YEU-CAU-KN-11-8-2026-ver-3.doc](goc/phieu-yeu-cau/BM.7.1.1-PHIEU-YEU-CAU-KN-11-8-2026-ver-3.doc) | Phiếu yêu cầu kiểm nghiệm (Viện YTCC TP.HCM) | Chưa có bản in |
| [BM.TT_.16.03-Phieu-yeu-cau-thu-nghiem-BH3-02-5-2024.docx](goc/phieu-yeu-cau/BM.TT_.16.03-Phieu-yeu-cau-thu-nghiem-BH3-02-5-2024.docx) | Phiếu yêu cầu thử nghiệm (Trung tâm Chất lượng Vùng 4) | Chưa có bản in |
| [PHIEU-YEU-CAU-KIEM-NGHIEM.docx](goc/phieu-yeu-cau/PHIEU-YEU-CAU-KIEM-NGHIEM.docx) | Phiếu yêu cầu kiểm nghiệm (IPH) | Chưa có bản in |
| [PHIẾU_GỞI_MẪU_THỬ_NGHIỆM_0011026_BG-TTTN.docx](<goc/phieu-yeu-cau/PHIẾU_GỞI_MẪU_THỬ_NGHIỆM_0011026_BG-TTTN.docx>) | Phiếu gửi mẫu kiểm nghiệm (Trọng Tín) | Chưa có bản in |
| [BÁO GIÁ YÊU CẦU THỬ NGHIỆM.docx](<goc/bao-gia/BÁO GIÁ YÊU CẦU THỬ NGHIỆM.docx>) | Bảng chào giá mẫu 0011026/BG-TTTN | Báo giá |
| [In tem đi lấy mẫu.pdf](<goc/tem/In tem đi lấy mẫu.pdf>) | Tem nhãn đi lấy mẫu | Chưa có bản in |
| [In tem Mẫu đã mã hóa.pdf](<goc/tem/In tem Mẫu đã mã hóa.pdf>) | Tem mẫu đã mã hóa | Tem mẫu |
| [KQ_MẪU_SONG_NGỮ_(KHÁC)_2_CẤP_CHỈ_TIÊU_HS.2608.00061/](<goc/ket-qua/KQ_MẪU_SONG_NGỮ_(KHÁC)_2_CẤP_CHỈ_TIÊU_HS.2608.00061>) | Kết quả song ngữ, mẫu loại "khác", chỉ tiêu 2 cấp: 5 file, mỗi mẫu một file (PTN.00246–00250) | Phiếu kết quả; chưa có nhóm chỉ tiêu 2 cấp |
| [KQ_MẪU_SONG_NGỮ_(KHÁC)_2_CẤP_CHỈ_TIÊU_HS.2608.00061.zip](<goc/ket-qua/KQ_MẪU_SONG_NGỮ_(KHÁC)_2_CẤP_CHỈ_TIÊU_HS.2608.00061.zip>) | Bản nén của thư mục trên | — |
| [KQ_MẪU_SONG_NGỮ_(KHÁC)_2_CẤP_CHỈ_TIÊU_PTN.002492608.docx](<goc/ket-qua/KQ_MẪU_SONG_NGỮ_(KHÁC)_2_CẤP_CHỈ_TIÊU_PTN.002492608.docx>) | Trùng nội dung file PTN.00249 trong thư mục trên | — |

## Tài liệu tham khảo (`tham-khao/`)

| File | Nội dung |
| --- | --- |
| [HSNL-IPH-2022-update02112022.pdf](tham-khao/HSNL-IPH-2022-update02112022.pdf) | Hồ sơ năng lực IPH |
| [NANG-LUC-KIEM-NGHIEM-VIEN-YTCC-THUC-PHAM-BENH-PHAM-TACN-NAM-2023-WEB.pdf](tham-khao/NANG-LUC-KIEM-NGHIEM-VIEN-YTCC-THUC-PHAM-BENH-PHAM-TACN-NAM-2023-WEB.pdf) | Danh mục năng lực kiểm nghiệm Viện YTCC |
| [CACH-LAY-MAU-THUC-PHAM.pdf](tham-khao/CACH-LAY-MAU-THUC-PHAM.pdf) | Hướng dẫn cách lấy mẫu thực phẩm (IPH) |

## Tài liệu MediLab in ra

Đường dẫn tính từ `src/core/modules/`.

| Tài liệu | Template | Model | Kiểu |
| --- | --- | --- | --- |
| Phiếu kết quả | Mẫu phiếu kết quả `.docx` do quản trị viên soạn trong ONLYOFFICE, khởi tạo bởi `sol_laboratory/services/report_docx.py`; không có ONLYOFFICE thì in bằng `sol_laboratory/views/testing/test_report_report.xml` | `medilab.test.report` | PDF A4 |
| Biên bản giao nhận mẫu | `sol_laboratory/views/sample_collection/handover_record_report.xml` | `medilab.handover.record` | PDF A4 |
| Tem mẫu | `sol_laboratory/views/sample_collection/sample_label_report.xml` | `medilab.sample` | PDF 50 × 30 mm |
| Phiếu gửi mẫu cho nhà thầu phụ | `sol_laboratory/views/sample_collection/subcontract_dispatch_report.xml` | `medilab.subcontract.dispatch` | PDF A4 |
| Báo cáo nhật ký kiểm toán | `sol_laboratory/views/system/audit_report_templates.xml` | `medilab.audit.report` | PDF A4 |
| Báo giá / đơn hàng | `sol_commerce/views/orders/sale_order_report.xml`, kế thừa báo giá của Odoo | `sale.order` | PDF A4 |
| Hóa đơn | `sol_commerce/views/invoicing/invoice_report.xml`, kế thừa hóa đơn của Odoo | `account.move` | PDF A4 |
| Phiếu thu | `sol_commerce/views/invoicing/payment_report.xml`, kế thừa phiếu thu của Odoo | `account.payment` | PDF A4 |
| Đối soát ngày | `sol_commerce/views/invoicing/reconciliation_report.xml` | `medilab.reconciliation.day` | PDF A4 |
| Tem vật chứa | `sol_inventory/views/stock/container_label_report.xml` | `stock.package` | PDF 2 × 1 in và 1.5 × 1 in |

Bản in QWeb của phiếu kết quả và biên bản giao nhận mẫu dùng chung đầu trang, tiêu đề và kiểu bảng trong
`sol_laboratory/views/system/report_document_templates.xml`.
