# SEMANTIC SEARCH EVALUATION REPORT (MILESTONE 03)

**Model:** `BAAI/bge-m3` (Dense, Dimension: 1024)  
**Vector Store:** Qdrant (Collection: `vietnamese_documents`, Metric: Cosine)  
**Date:** 2026-12-03 19:08:08

---

## 1. Executive Summary

| Metric | Result | Target | Status |
|---|---|---|---|
| **Top-1 Retrieval Accuracy** | **68.75%** | ≥ 80.0% | FAIL |
| **Top-3 Retrieval Accuracy** | **93.75%** | ≥ 95.0% | FAIL |
| **Average Top-1 Similarity Score** | **0.6172** | ≥ 0.60 | PASS |
| **Average Search Latency** | **42.6 ms** | ≤ 200 ms | PASS |

---

## 2. Detailed Query Evaluation

| ID | Category | Natural Language Query | Top-1 Matched Document | Top-1 Score | Top-1 Match | Top-3 Match | Latency (ms) |
|---|---|---|---|---|---|---|---|
| Q01 | Legal/Contract | Điều khoản hiệu lực hợp đồng và bảo mật thông tin dịch vụ CNTT | `pdf_text_01_hop_dong_dich_vu_cntt.pdf` | 0.6289 | ✅ PASS | ✅ PASS | 57.34 |
| Q02 | Finance/Contract | Lộ trình tạm ứng thanh toán dịch vụ phần mềm và thuế suất GTGT 10% | `pdf_text_01_hop_dong_dich_vu_cntt.pdf` | 0.6456 | ✅ PASS | ✅ PASS | 44.72 |
| Q03 | Finance/Report | Báo cáo hoạt động kinh doanh doanh thu thuần và lợi nhuận gộp sau thuế quý 3 | `pdf_text_02_bao_cao_tai_chinh_quy.pdf` | 0.6189 | ✅ PASS | ✅ PASS | 47.35 |
| Q04 | Finance/Risk | Phân tích rủi ro tài chính và biến động chi phí vận hành doanh nghiệp | `docx_02_de_xuat_du_an_rag.docx` | 0.5669 | ❌ FAIL | ✅ PASS | 58.15 |
| Q05 | Invoice/Scanned | Hóa đơn giá trị gia tăng số tiền thanh toán thuế VAT thiết bị mạng | `pdf_scan_01_hoa_don_vat.pdf` | 0.5980 | ✅ PASS | ✅ PASS | 39.61 |
| Q06 | Invoice/Tax | Mã số thuế đơn vị bán hàng và tổng tiền thanh toán hóa đơn điện tử | `pdf_scan_01_hoa_don_vat.pdf` | 0.6451 | ✅ PASS | ✅ PASS | 49.87 |
| Q07 | Operations/Handover | Biên bản nghiệm thu và bàn giao sản phẩm dự án nền tảng AI | `xlsx_01_ke_hoach_ngan_sach_2026.xlsx` | 0.6309 | ❌ FAIL | ❌ FAIL | 39.24 |
| Q08 | Operations/Criteria | Đánh giá tiêu chí kỹ thuật bàn giao hệ thống và chữ ký đại diện hai bên | `pdf_scan_02_bien_ban_nghiem_thu.pdf` | 0.5626 | ✅ PASS | ✅ PASS | 45.62 |
| Q09 | Policy/HR | Quy chế làm việc văn hóa ứng xử nội bộ và chính sách làm việc hybrid | `docx_01_quy_che_noi_bo_doanh_nghiep.docx` | 0.6048 | ✅ PASS | ✅ PASS | 29.73 |
| Q10 | HR/Salary | Khung bậc lương kỹ sư AI và chính sách khen thưởng milestone | `docx_01_quy_che_noi_bo_doanh_nghiep.docx` | 0.6469 | ✅ PASS | ✅ PASS | 39.59 |
| Q11 | AI Proposal | Bản đề xuất dự án phát triển hệ thống Document Intelligence và RAG tiếng Việt | `docx_02_de_xuat_du_an_rag.docx` | 0.7924 | ✅ PASS | ✅ PASS | 50.34 |
| Q12 | Technical/Roadmap | Lộ trình 5 cột mốc triển khai và dự toán hạ tầng GPU Cloud cho RAG | `pdf_text_02_bao_cao_tai_chinh_quy.pdf` | 0.5905 | ❌ FAIL | ✅ PASS | 37.57 |
| Q13 | Budget/Spreadsheet | Bảng tính kế hoạch phân bổ ngân sách chi tiết chi phí quý 1 năm 2026 | `pdf_complex_01_bang_gia_dich_vu_cloud.pdf` | 0.5805 | ❌ FAIL | ✅ PASS | 23.94 |
| Q14 | HR/Spreadsheet | Danh sách nhân sự phân công phụ trách dự án và theo dõi ngày nghỉ phép | `xlsx_02_quan_ly_nhan_su_va_du_an.xlsx` | 0.5719 | ✅ PASS | ✅ PASS | 32.46 |
| Q15 | Cloud/Pricing | Bảng báo giá các gói dịch vụ Starter Pro Enterprise hạ tầng Cloud Server và API | `pdf_complex_01_bang_gia_dich_vu_cloud.pdf` | 0.6237 | ✅ PASS | ✅ PASS | 38.88 |
| Q16 | Tech/Newsletter | Bản tin đổi mới công nghệ và xu hướng ứng dụng trí tuệ nhân tạo Việt Nam | `pdf_text_02_bao_cao_tai_chinh_quy.pdf` | 0.5672 | ❌ FAIL | ✅ PASS | 47.74 |

---

## 3. Query Results Breakdown & Retrieved Snippets

### Q01 - Điều khoản hiệu lực hợp đồng và bảo mật thông tin dịch vụ CNTT

- **Category:** Legal/Contract
- **Expected Domain Keyword:** `hop_dong_dich_vu_cntt`
- **Retrieval Latency:** 57.34 ms

| Rank | Score | Source File | Page | Type | Content Snippet |
|---|---|---|---|---|---|
| 1 🎯 | 0.6289 | `pdf_text_01_hop_dong_dich_vu_cntt.pdf` | 3 | paragraph | 6.2 Không bên nào được phép cung cấp dữ liệu huấn luyện hoặc kết quả trích xuất cho bất kỳ bên thứ ba nào. ĐIỀU 7: HIỆU ... |
| 2 📄 | 0.5979 | `pdf_complex_01_bang_gia_dich_vu_cloud.pdf` | 2 | paragraph | Điều khoản kỹ thuật và bảo mật: ­ Tất cả dữ liệu tài liệu truyền tải qua API được mã hóa đầu cuối bằng chuẩn TLS 1.3. ­ ... |
| 3 📄 | 0.5598 | `pdf_complex_01_bang_gia_dich_vu_cloud.pdf` | 2 | paragraph | CHÍNH SÁCH CHIẾT KHẤU VÀ ĐIỀU KHOẢN HỖ TRỢ KỸ THUẬT 1. Chính sách ưu đãi cam kết dài hạn: ­ Khách hàng ký hợp đồng 06 th... |

### Q02 - Lộ trình tạm ứng thanh toán dịch vụ phần mềm và thuế suất GTGT 10%

- **Category:** Finance/Contract
- **Expected Domain Keyword:** `hop_dong_dich_vu_cntt`
- **Retrieval Latency:** 44.72 ms

| Rank | Score | Source File | Page | Type | Content Snippet |
|---|---|---|---|---|---|
| 1 🎯 | 0.6456 | `pdf_text_01_hop_dong_dich_vu_cntt.pdf` | 2 | paragraph | Giá đã bao gồm thuế GTGT 10%. 3.2 Lộ trình thanh toán được chia làm 03 đợt: ­ Đợt 1: Tạm ứng 30% giá trị hợp đồng tương ... |
| 2 📄 | 0.5415 | `pdf_scan_01_hoa_don_vat.pdf` | 1 | heading | HÓA ĐO'N GIÁ TRI GIA TNG (VAT INVOICE) |
| 3 📄 | 0.5401 | `pdf_text_02_bao_cao_tai_chinh_quy.pdf` | 1 | paragraph | Các sản phẩm chủ lực bao gồm: Hệ thống bóc tách hóa đơn VAT điện tử, nền tảng phân tích hợp đồng kinh tế và trợ lý ảo ph... |

### Q03 - Báo cáo hoạt động kinh doanh doanh thu thuần và lợi nhuận gộp sau thuế quý 3

- **Category:** Finance/Report
- **Expected Domain Keyword:** `bao_cao_tai_chinh`
- **Retrieval Latency:** 47.35 ms

| Rank | Score | Source File | Page | Type | Content Snippet |
|---|---|---|---|---|---|
| 1 🎯 | 0.6189 | `pdf_text_02_bao_cao_tai_chinh_quy.pdf` | 2 | paragraph | II. KẾT QUẢ TÀI CHÍNH TỔNG HỢP QUÝ 3 NĂM 2026 Đơn vị tính: Triệu Việt Nam Đồng (VND) Bảng 1 dưới đây tổng hợp các chỉ số... |
| 2 📄 | 0.5922 | `docx_02_de_xuat_du_an_rag.docx` | - | heading | 3. DỰ TOÁN NGÂN SÁCH VÀ HẠ TẦNG KỸ THUẬT |
| 3 🎯 | 0.5471 | `pdf_text_02_bao_cao_tai_chinh_quy.pdf` | 1 | paragraph | CÔNG TY CỔ PHẦN CÔNG NGHỆ THÔNG MINH VIỆT Số 15 Đại lộ Thăng Long, Cầu Giấy, Hà Nội BÁO CÁO HOẠT ĐỘNG KINH DOANH VÀ TÀI ... |

### Q04 - Phân tích rủi ro tài chính và biến động chi phí vận hành doanh nghiệp

- **Category:** Finance/Risk
- **Expected Domain Keyword:** `bao_cao_tai_chinh`
- **Retrieval Latency:** 58.15 ms

| Rank | Score | Source File | Page | Type | Content Snippet |
|---|---|---|---|---|---|
| 1 📄 | 0.5669 | `docx_02_de_xuat_du_an_rag.docx` | - | heading | 3. DỰ TOÁN NGÂN SÁCH VÀ HẠ TẦNG KỸ THUẬT |
| 2 🎯 | 0.5535 | `pdf_text_02_bao_cao_tai_chinh_quy.pdf` | 3 | paragraph | III. ĐÁNH GIÁ RỦI RO VÀ BIỆN PHÁP QUẢN TRỊ 1. Rủi ro hạ tầng điện toán đám mây và GPU: ­ Tình trạng khan hiếm chip tính ... |
| 3 📄 | 0.5408 | `xlsx_01_ke_hoach_ngan_sach_2026.xlsx` | - | table | Bảng (DuPhongRuiRo): \| Mã rủi ro \| Tên rủi ro tiềm ẩn \| Mức độ \| Dự phòng (VND) \| Ngày rà soát \| Phương án xử lý \| \| ---... |

### Q05 - Hóa đơn giá trị gia tăng số tiền thanh toán thuế VAT thiết bị mạng

- **Category:** Invoice/Scanned
- **Expected Domain Keyword:** `hoa_don_vat`
- **Retrieval Latency:** 39.61 ms

| Rank | Score | Source File | Page | Type | Content Snippet |
|---|---|---|---|---|---|
| 1 🎯 | 0.5980 | `pdf_scan_01_hoa_don_vat.pdf` | 1 | table | Bảng (Dữ liệu): \| STT \| Tên hàng hóa, dich vu \| DVT \| SL \| Đon giá \| Thành tin \| \| --- \| --- \| --- \| --- \| --- \| --- \| \|... |
| 2 🎯 | 0.5549 | `pdf_scan_01_hoa_don_vat.pdf` | 1 | heading | HÓA ĐO'N GIÁ TRI GIA TNG (VAT INVOICE) |
| 3 📄 | 0.5549 | `xlsx_01_ke_hoach_ngan_sach_2026.xlsx` | - | table | Bảng (ChiTietChiPhiQuy1): \| Mã chứng từ \| Ngày hạch toán \| Khoản mục chi phí \| Đơn vị nhận \| Số tiền (VND) \| Mã dự án \| ... |

### Q06 - Mã số thuế đơn vị bán hàng và tổng tiền thanh toán hóa đơn điện tử

- **Category:** Invoice/Tax
- **Expected Domain Keyword:** `hoa_don_vat`
- **Retrieval Latency:** 49.87 ms

| Rank | Score | Source File | Page | Type | Content Snippet |
|---|---|---|---|---|---|
| 1 🎯 | 0.6451 | `pdf_scan_01_hoa_don_vat.pdf` | 1 | table | Bảng (Dữ liệu): \| STT \| Tên hàng hóa, dich vu \| DVT \| SL \| Đon giá \| Thành tin \| \| --- \| --- \| --- \| --- \| --- \| --- \| \|... |
| 2 📄 | 0.5798 | `pdf_text_01_hop_dong_dich_vu_cntt.pdf` | 2 | paragraph | Giá đã bao gồm thuế GTGT 10%. 3.2 Lộ trình thanh toán được chia làm 03 đợt: ­ Đợt 1: Tạm ứng 30% giá trị hợp đồng tương ... |
| 3 📄 | 0.5782 | `pdf_text_02_bao_cao_tai_chinh_quy.pdf` | 2 | paragraph | II. KẾT QUẢ TÀI CHÍNH TỔNG HỢP QUÝ 3 NĂM 2026 Đơn vị tính: Triệu Việt Nam Đồng (VND) Bảng 1 dưới đây tổng hợp các chỉ số... |

### Q07 - Biên bản nghiệm thu và bàn giao sản phẩm dự án nền tảng AI

- **Category:** Operations/Handover
- **Expected Domain Keyword:** `bien_ban_nghiem_thu`
- **Retrieval Latency:** 39.24 ms

| Rank | Score | Source File | Page | Type | Content Snippet |
|---|---|---|---|---|---|
| 1 📄 | 0.6309 | `xlsx_01_ke_hoach_ngan_sach_2026.xlsx` | - | table | Bảng (TongQuanNganSach): \| Mã dự án \| Tên dự án AI \| Khối phụ trách \| Ngày phê duyệt \| Ngân sách duyệt (VND) \| Đã giải n... |
| 2 📄 | 0.6138 | `pdf_complex_02_ban_tin_cong_nghe_hai_cot.pdf` | 2 | paragraph | Dự án cam kết mang lại giải pháp công nghệ làm chủ hoàn toàn, đóng góp tích cực vào hệ sinh thái AI quốc gia. |
| 3 📄 | 0.5914 | `xlsx_01_ke_hoach_ngan_sach_2026.xlsx` | - | table | Bảng (TongQuanNganSach): \| Mã dự án \| Tên dự án AI \| Khối phụ trách \| Ngày phê duyệt \| Ngân sách duyệt (VND) \| Đã giải n... |

### Q08 - Đánh giá tiêu chí kỹ thuật bàn giao hệ thống và chữ ký đại diện hai bên

- **Category:** Operations/Criteria
- **Expected Domain Keyword:** `bien_ban_nghiem_thu`
- **Retrieval Latency:** 45.62 ms

| Rank | Score | Source File | Page | Type | Content Snippet |
|---|---|---|---|---|---|
| 1 🎯 | 0.5626 | `pdf_scan_02_bien_ban_nghiem_thu.pdf` | 1 | paragraph | - Cán b k thut: Ông Phm Hoàng Long - Trưng nhóm Kin trúc sư Al BÊN NHN (BÊN A): CÔNG TY CÔ PHÀN CÔNG NGHĘ ALPHA VIĘT NAM... |
| 2 📄 | 0.5544 | `pdf_text_01_hop_dong_dich_vu_cntt.pdf` | 3 | paragraph | ĐIỀU 5: QUYỀN VÀ NGHĨA VỤ CỦA BÊN B 5.1 Đảm bảo hệ thống vận hành liên tục, bảo mật tuyệt đối dữ liệu văn bản nội bộ của... |
| 3 📄 | 0.5479 | `pdf_complex_02_ban_tin_cong_nghe_hai_cot.pdf` | 2 | paragraph | Dự án cam kết mang lại giải pháp công nghệ làm chủ hoàn toàn, đóng góp tích cực vào hệ sinh thái AI quốc gia. |

### Q09 - Quy chế làm việc văn hóa ứng xử nội bộ và chính sách làm việc hybrid

- **Category:** Policy/HR
- **Expected Domain Keyword:** `quy_che_noi_bo`
- **Retrieval Latency:** 29.73 ms

| Rank | Score | Source File | Page | Type | Content Snippet |
|---|---|---|---|---|---|
| 1 🎯 | 0.6048 | `docx_01_quy_che_noi_bo_doanh_nghiep.docx` | - | paragraph | Điều 2. Chế độ làm việc linh hoạt (Hybrid Working): 1. Khối kỹ thuật và R&D được áp dụng mô hình làm việc linh hoạt: tối... |
| 2 🎯 | 0.5526 | `docx_01_quy_che_noi_bo_doanh_nghiep.docx` | - | paragraph | Điều 1. Phạm vi điều chỉnh và đối tượng áp dụng: Quy chế này quy định về thời giờ làm việc, thời giờ nghỉ ngơi, văn hóa ... |
| 3 🎯 | 0.4872 | `docx_01_quy_che_noi_bo_doanh_nghiep.docx` | - | heading | QUY CHẾ QUẢN LÝ NỘI BỘ VÀ CHÍNH SÁCH ĐÃI NGỘ NHÂN TÀI AI |

### Q10 - Khung bậc lương kỹ sư AI và chính sách khen thưởng milestone

- **Category:** HR/Salary
- **Expected Domain Keyword:** `quy_che_noi_bo`
- **Retrieval Latency:** 39.59 ms

| Rank | Score | Source File | Page | Type | Content Snippet |
|---|---|---|---|---|---|
| 1 🎯 | 0.6469 | `docx_01_quy_che_noi_bo_doanh_nghiep.docx` | - | paragraph | Điều 1. Phạm vi điều chỉnh và đối tượng áp dụng: Quy chế này quy định về thời giờ làm việc, thời giờ nghỉ ngơi, văn hóa ... |
| 2 🎯 | 0.6299 | `docx_01_quy_che_noi_bo_doanh_nghiep.docx` | - | table | Bảng (Dữ liệu): \| Cấp bậc \| Chức danh chuyên môn \| Lương cơ bản (VND) \| Phụ cấp chứng chỉ \| Yêu cầu kinh nghiệm \| \| --- ... |
| 3 🎯 | 0.6053 | `docx_01_quy_che_noi_bo_doanh_nghiep.docx` | - | table | Bảng (Dữ liệu): \| Cấp bậc \| Chức danh chuyên môn \| Lương cơ bản (VND) \| Phụ cấp chứng chỉ \| Yêu cầu kinh nghiệm \| \| --- ... |

### Q11 - Bản đề xuất dự án phát triển hệ thống Document Intelligence và RAG tiếng Việt

- **Category:** AI Proposal
- **Expected Domain Keyword:** `de_xuat_du_an_rag`
- **Retrieval Latency:** 50.34 ms

| Rank | Score | Source File | Page | Type | Content Snippet |
|---|---|---|---|---|---|
| 1 🎯 | 0.7924 | `docx_02_de_xuat_du_an_rag.docx` | - | heading | BẢN ĐỀ XUẤT DỰ ÁN: NỀN TẢNG DOCUMENT INTELLIGENCE & RAG TIẾNG VIỆT |
| 2 📄 | 0.7478 | `pdf_text_01_hop_dong_dich_vu_cntt.pdf` | 1 | paragraph | và triển khai nền tảng Document Intelligence & RAG tiếng Việt nhằm tự động hóa việc đọc, phân loại, bóc tách dữ liệu từ ... |
| 3 📄 | 0.6684 | `pdf_text_02_bao_cao_tai_chinh_quy.pdf` | 1 | paragraph | THƯ NGỎ CỦA BAN TỔNG GIÁM ĐỐC Kính gửi Quý Cổ đông, Đối tác và toàn thể Cán bộ Nhân viên, Quý 3 năm 2026 ghi nhận bước c... |

### Q12 - Lộ trình 5 cột mốc triển khai và dự toán hạ tầng GPU Cloud cho RAG

- **Category:** Technical/Roadmap
- **Expected Domain Keyword:** `de_xuat_du_an_rag`
- **Retrieval Latency:** 37.57 ms

| Rank | Score | Source File | Page | Type | Content Snippet |
|---|---|---|---|---|---|
| 1 📄 | 0.5905 | `pdf_text_02_bao_cao_tai_chinh_quy.pdf` | 3 | paragraph | III. ĐÁNH GIÁ RỦI RO VÀ BIỆN PHÁP QUẢN TRỊ 1. Rủi ro hạ tầng điện toán đám mây và GPU: ­ Tình trạng khan hiếm chip tính ... |
| 2 🎯 | 0.5807 | `docx_02_de_xuat_du_an_rag.docx` | - | table | Bảng (Dữ liệu): \| Cột mốc \| Tên giai đoạn \| Phạm vi công việc trọng tâm \| Thời hạn \| Trạng thái \| \| --- \| --- \| --- \| --... |
| 3 🎯 | 0.5783 | `docx_02_de_xuat_du_an_rag.docx` | - | paragraph | Dự án được phân kỳ triển khai thành 05 cột mốc chiến lược (Milestones) theo mô hình Agile, đảm bảo từng giai đoạn đều có... |

### Q13 - Bảng tính kế hoạch phân bổ ngân sách chi tiết chi phí quý 1 năm 2026

- **Category:** Budget/Spreadsheet
- **Expected Domain Keyword:** `ke_hoach_ngan_sach`
- **Retrieval Latency:** 23.94 ms

| Rank | Score | Source File | Page | Type | Content Snippet |
|---|---|---|---|---|---|
| 1 📄 | 0.5805 | `pdf_complex_01_bang_gia_dich_vu_cloud.pdf` | 1 | paragraph | Chi phí được thanh toán định kỳ vào ngày 01 hàng tháng qua hình thức chuyển khoản ngân hàng. |
| 2 📄 | 0.5599 | `docx_02_de_xuat_du_an_rag.docx` | - | paragraph | Bảng 2 ước tính chi phí đầu tư hạ tầng phần cứng và dịch vụ điện toán đám mây cho giai đoạn thử nghiệm (PoC) và vận hành... |
| 3 🎯 | 0.5584 | `xlsx_01_ke_hoach_ngan_sach_2026.xlsx` | - | table | Bảng (ChiTietChiPhiQuy1): \| Mã chứng từ \| Ngày hạch toán \| Khoản mục chi phí \| Đơn vị nhận \| Số tiền (VND) \| Mã dự án \| ... |

### Q14 - Danh sách nhân sự phân công phụ trách dự án và theo dõi ngày nghỉ phép

- **Category:** HR/Spreadsheet
- **Expected Domain Keyword:** `quan_ly_nhan_su`
- **Retrieval Latency:** 32.46 ms

| Rank | Score | Source File | Page | Type | Content Snippet |
|---|---|---|---|---|---|
| 1 🎯 | 0.5719 | `xlsx_02_quan_ly_nhan_su_va_du_an.xlsx` | - | table | Bảng (TheoDoiNghiPhep): \| Mã đơn \| Họ tên nhân viên \| Ngày bắt đầu nghỉ \| Số ngày nghỉ \| Loại nghỉ phép \| Người duyệt \| ... |
| 2 🎯 | 0.5245 | `xlsx_02_quan_ly_nhan_su_va_du_an.xlsx` | - | table | Bảng (PhanCongDuAn): \| Mã PC \| Tên dự án \| Nhân sự phụ trách \| Vai trò \| Ngày bắt đầu \| Ngày kết thúc dự kiến \| Tiến độ ... |
| 3 🎯 | 0.5165 | `xlsx_02_quan_ly_nhan_su_va_du_an.xlsx` | - | table | Bảng (DanhSachNhanSu): \| Mã NV \| Họ và tên \| Phòng ban \| Chức danh \| Ngày vào làm \| Email \| Điện thoại liên hệ \| Điểm KP... |

### Q15 - Bảng báo giá các gói dịch vụ Starter Pro Enterprise hạ tầng Cloud Server và API

- **Category:** Cloud/Pricing
- **Expected Domain Keyword:** `bang_gia_dich_vu_cloud`
- **Retrieval Latency:** 38.88 ms

| Rank | Score | Source File | Page | Type | Content Snippet |
|---|---|---|---|---|---|
| 1 🎯 | 0.6237 | `pdf_complex_01_bang_gia_dich_vu_cloud.pdf` | 1 | paragraph | Hạn mức trích xuất API 10.000 trang/tháng 100.000 trang/tháng Không giới hạn Hỗ trợ OCR tài liệu scan Tối đa 500 trang/t... |
| 2 📄 | 0.5940 | `docx_02_de_xuat_du_an_rag.docx` | - | paragraph | Bảng 2 ước tính chi phí đầu tư hạ tầng phần cứng và dịch vụ điện toán đám mây cho giai đoạn thử nghiệm (PoC) và vận hành... |
| 3 🎯 | 0.5696 | `pdf_complex_01_bang_gia_dich_vu_cloud.pdf` | 2 | paragraph | 2. Bảng giá dịch vụ cộng thêm (Add­on Services): Dịch vụ bổ sung Quy cách đóng gói Đơn giá (VND) Thêm GPU NVIDIA L4 01 G... |

### Q16 - Bản tin đổi mới công nghệ và xu hướng ứng dụng trí tuệ nhân tạo Việt Nam

- **Category:** Tech/Newsletter
- **Expected Domain Keyword:** `ban_tin_cong_nghe`
- **Retrieval Latency:** 47.74 ms

| Rank | Score | Source File | Page | Type | Content Snippet |
|---|---|---|---|---|---|
| 1 📄 | 0.5672 | `pdf_text_02_bao_cao_tai_chinh_quy.pdf` | 1 | paragraph | CÔNG TY CỔ PHẦN CÔNG NGHỆ THÔNG MINH VIỆT Số 15 Đại lộ Thăng Long, Cầu Giấy, Hà Nội BÁO CÁO HOẠT ĐỘNG KINH DOANH VÀ TÀI ... |
| 2 📄 | 0.5365 | `docx_02_de_xuat_du_an_rag.docx` | - | paragraph | Hệ thống Trích xuất Tri thức, Tìm kiếm Ngữ nghĩa và Trợ lý AI Chuyên sâu cho Doanh nghiệp Việt |
| 3 🎯 | 0.5240 | `pdf_complex_02_ban_tin_cong_nghe_hai_cot.pdf` | 1 | paragraph | BẢN TIN ĐỔI MỚI CÔNG NGHỆ VÀ TRÍ TUỆ NHÂN TẠO VIỆT NAM Chuyên san Nghiên cứu Ứng dụng Document Intelligence & RAG trong ... |

