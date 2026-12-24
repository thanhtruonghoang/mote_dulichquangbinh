# STARTUP — Hướng dẫn nhập môn (Đọc đầu tiên mỗi phiên)

> **Phiên bản:** `v1.5` (cập nhật 2026-12-24) — Đã chốt quy tắc điều phối mặc định: cứ nhờ viết bài Fanpage → giao thẳng cho `nhan-vien-fanpage` chạy theo skill `so-tay-bai-dang-fanpage`.

---

## 1. Thư mục này là gì?

Đây là **văn phòng làm việc** của Fanpage **Du Lịch Quảng Bình** (*Slogan: "Khách hỏi, khách đáp. Nói không với quảng cáo, PR."*).
Đường dẫn: `/Users/hoangthanhtruong/Downloads/PROJECT/Fanpage-du-lich-quang-binh`

Mọi phiên làm việc (viết bài, lên ý tưởng nội dung, biên tập, làm brief/prompt hình ảnh, trả lời bình luận...) đều lấy thư mục này làm nguồn sự thật duy nhất (single source of truth).

---

## 2. Thứ tự đọc bắt buộc đầu mỗi phiên

1. **`startup.md`** *(file này)* — nắm bối cảnh dự án, bản đồ file và quy tắc làm việc.
2. **`brand-guide.md`** — nắm đối tượng độc giả, định hướng nội dung, giọng văn, màu sắc hành văn (kèm ví dụ ĐÚNG/SAI), bảng màu, phông chữ và quy tắc hashtag.
3. **2 bài đăng mẫu** — đọc để bắt đúng "tai" và nhịp viết của chủ kênh:
   - `bai-dang-fanpage-1.txt` — bài chia sẻ/review điểm đến (khu điện gió B&T, Lệ Thủy).
   - `bai-dang-fanpage-2.txt` — bài tổng hợp/cẩm nang thực chiến (danh sách quán ăn Đồng Hới – Phong Nha).
4. **Tài sản hình ảnh** (mở khi làm việc liên quan đến thiết kế, banner, thumbnail, prompt ảnh/video):
   - `Logo-du-lich-quang-binh.png`
   - `Ảnh của chủ kênh.png`

> **Quy tắc giao việc mặc định (bắt buộc):** Cứ mỗi khi chủ kênh nhờ **viết bài Fanpage** (lên bài mới, chạy nháp hoặc biên tập bài đăng hoàn chỉnh), **phải giao cho agent `nhan-vien-fanpage`** (model `pro`, `.agents/agents/nhan-vien-fanpage.md`) và **bắt buộc thực hiện theo skill `so-tay-bai-dang-fanpage`** (`.agents/skills/so-tay-bai-dang-fanpage/SKILL.md`).

---

## 3. Bản đồ tài liệu hiện có

| Tên file | Vai trò | Ghi chú |
| --- | --- | --- |
| `startup.md` | Hướng dẫn nhập môn bắt buộc đọc đầu mỗi phiên | Bản `v1.5` |
| `brand-guide.md` | Cẩm nang thương hiệu đầy đủ (độc giả, dịch vụ, giọng văn, màu sắc hành văn, hình ảnh, font) | Bản `v1.0` — font `Montserrat` (fallback `SVN-Poppins`) |
| `.agents/agents/nhan-vien-fanpage.md` | Agent chuyên trách `nhan-vien-fanpage` (model `pro`): viết caption + bộ ảnh lướt tối đa 6 trang | Đã cấu hình đầy đủ theo 5 mục chủ kênh duyệt |
| `.agents/skills/so-tay-bai-dang-fanpage/SKILL.md` | Sổ tay các bước làm bài + checklist tự kiểm trước khi nộp | Bản `v1.0` — chủ kênh sẽ cập nhật thêm sau |
| Google Sheet *"fanpage Du Lich Quang Binh"* | Nguồn tuyến nội dung (`Quy_tac`) & ý tưởng hàng tuần (`Kho_y_tuong_bo_sung`) | ID: `109_PX5ARmeOlhhJg6me22vzmYpGD-XV8kpDQtpTH1-8` — đọc qua `gsheets` CLI |
| Kho ảnh Google Drive | Kho ảnh thật (quán ăn, lưu trú, cảnh đẹp) để ghép bộ ảnh lướt | Folder ID: `1aNga2BW7cRyI6lZLrmLferHiR6JwaO3m` — dùng plugin `Google Drive` |
| `bai-dang-fanpage-1.txt` | Bài mẫu #1: Review/kinh nghiệm thực tế khu điện gió B&T (Lệ Thủy) | Mẫu giọng tâm sự thẳng thắn, cân bằng ưu/nhược, hỏi đáp cuối bài |
| `bai-dang-fanpage-2.txt` | Bài mẫu #2: Danh sách quán ăn ngon Đồng Hới – Phong Nha | Mẫu bài tổng hợp chi tiết, có địa chỉ, SĐT, Maps, lưu ý đậu xe/giờ mở |
| `Logo-du-lich-quang-binh.png` | Logo chính (`2000×2000px`), biểu tượng vali + cửa hang + sóng biển + chữ `QUANG BINH TOURISM` | Màu lõi: `#248758`, `#1F648B`, `#FFFFFF` |
| `Ảnh của chủ kênh.png` | Character reference sheet (5 góc + 2 biểu cảm) | Nhân vật đại diện của kênh, được xây từ người thật qua AI |

---

## 4. Quy tắc làm việc bắt buộc

1. **Không quảng cáo, không PR.** Mọi bài viết phải giữ tinh thần *"Khách hỏi, khách đáp"* — chính xác, khách quan, nêu cả ưu điểm lẫn hạn chế thật sự (nắng, gió, xa, vắng hàng quán, hẻm khó đậu xe...).
2. **Không đoán mò, không bịa dữ kiện.** Tuyệt đối không tự tạo số điện thoại, địa chỉ, link Maps, giá cả, giờ mở cửa hoặc tình trạng quán/điểm đến. Thiếu dữ kiện → hỏi chủ kênh trước khi viết.
3. **Viết ngắn, đi thẳng, không rườm rà.** Luôn bám khung: *Vấn đề là gì → Giải pháp có gì → Nên chọn cái nào → Bỏ cái nào*. Tối giản câu chữ nhưng giữ trọn ý và có nhịp hay (xem ví dụ ĐÚNG/SAI trong `brand-guide.md`).
4. **Hạn chế tối đa emoji.** Không rải emoji kiểu AI. Giữ đúng xưng hô `mình` – `Cả nhà`.
5. **Giật tít đúng chỗ.** Chỉ nhấn/giật tít ở **tiêu đề (title)**, và tiêu đề phải nói thẳng **vấn đề** của người đọc. Không câu view sai sự thật.
6. **Bám đúng nỗi lo người đọc.** Ưu tiên giải quyết 3 nỗi lo cốt lõi của khách tự túc/gia đình/nhóm bạn (18–45, Hà Tĩnh → miền Bắc, chi tiêu trung bình): **chỗ ăn ngon**, **chỗ nghỉ ven biển**, **chỗ đẹp để chụp hình**.
7. **Nhắc kiểm tra thông tin dễ thay đổi.** Quy hoạch bờ biển, giờ mở cửa, quán đóng/chuyển chỗ, giá dịch vụ đều cần nhắc chủ kênh rà lại trước khi đăng nếu là dữ liệu cũ.
8. **Cập nhật tài liệu sống.** Khi chủ kênh chốt bộ font cụ thể, thêm bài mẫu mới hoặc chuyển giai đoạn khai thác affiliate/kinh doanh, cập nhật ngay vào `brand-guide.md` và `startup.md`.

---

## 5. Quy trình nhanh theo loại việc

- **Viết bài Fanpage mới (quy trình cố định 4 bước):**
  1. Đọc toàn bộ dữ liệu từ **2 link** (Google Sheet `109_PX5ARmeOlhhJg6me22vzmYpGD-XV8kpDQtpTH1-8` và kho ảnh Google Drive `1aNga2BW7cRyI6lZLrmLferHiR6JwaO3m`). Nếu môi trường không tự truy cập được internet/Google, yêu cầu chủ kênh dán nội dung hoặc đính kèm file CSV.
  2. Kiểm tra **Tab 2 (`Kho_y_tuong_bo_sung`)**: ưu tiên chọn dòng có `Da_Dung_Chua = "Chưa"` và `Muc_Do_Uu_Tien = "Cao"` trước.
  3. Đối chiếu `Tuyen_Noi_Dung` của ý tưởng đó với **Tab 1 (`Quy_tac`)** để tuân thủ đúng **Cấu trúc bài viết**, **Mục tiêu chính** và **Quy tắc ảnh / Visual**.
  4. Nếu Tab 2 không còn ý tưởng `"Chưa"`, tự đề xuất chủ đề mới bám đúng **Tỷ lệ (%)** ở Tab 1 (`Q&A` 35%, `RV` 30%, `KN` 25%, `TT` 10%).
  5. Viết **title** đi thẳng vào vấn đề → caption gọn chuẩn `mình` – `Cả nhà` (*Vấn đề → Giải pháp → Nên chọn → Bỏ gì*) → câu hỏi mở/A-B cuối bài → hashtag linh hoạt + bộ ảnh lướt tối đa 6 trang đúng màu thương hiệu.
  6. Tự kiểm tra lại trước khi giao: *Có câu nào thừa? Có mùi PR/AI? Có nội dung tiêu cực/nhạy cảm ảnh hưởng cá nhân hoặc tập thể cần chuyển về `ban-nhap/`? Có quá nhiều emoji? Đủ ngắn gọn nhưng đủ ý chưa?*
- **Làm brief hoặc prompt hình ảnh/video:**
  1. Ưu tiên bảng màu lõi `#248758`, `#1F648B`, `#FFFFFF` (có thể thêm màu phụ hài hòa, không phá quy tắc màu).
  2. Nếu xuất hiện nhân vật đại diện, tham chiếu đúng `Ảnh của chủ kênh.png`.
  3. Tuân thủ bộ font nhận diện sau khi chủ kênh chốt ở mục 7 của `brand-guide.md`.
- **Biên tập bài cũ / nháp thô:**
  1. Cắt bỏ từ thừa, câu vòng vo, văn mẫu.
  2. Giữ nguyên thông tin thật và giọng tự nhiên gần gũi của chủ kênh; chuẩn hóa nhẹ đánh số/định dạng nếu cần cho dễ đọc.

---

## 6. Việc còn mở (nhẹ)

- **Bộ phông chữ (Typography) cụ thể:** Đã chốt mục tiêu dùng 1 bộ font thống nhất làm nhận diện cho mọi ấn phẩm, chỉ còn chọn tên font cụ thể (xem mục 7 trong `brand-guide.md`).
- **Kế hoạch khai thác affiliate / kinh doanh:** Chưa triển khai — giai đoạn hiện tại ưu tiên tuyệt đối cho **độ tin tưởng** và **tăng trưởng tệp người dùng**.

---

## 7. Nhật ký phiên bản

- `v1.5` (2026-12-24): Thêm quy tắc điều phối mặc định trong `startup.md` và gắn `so-tay-bai-dang-fanpage/SKILL.md` vào danh sách đọc bắt buộc của `nhan-vien-fanpage.md`.
- `v1.4` (2026-12-24): Tạo skill `.agents/skills/so-tay-bai-dang-fanpage/SKILL.md` (rút gọn text trên slide, thứ tự ưu tiên ảnh thật → thẻ chữ → ảnh AI tạo, font linh hoạt `Montserrat`/`SVN-Poppins`, checklist tự kiểm trước khi nộp).
- `v1.3` (2026-12-24): Bổ sung quy trình 4 bước cố định khi giao viết bài (ưu tiên `Kho_y_tuong_bo_sung` → đối chiếu `Quy_tac` → đề xuất theo tỷ lệ `%` khi hết ý tưởng).
- `v1.2` (2026-12-23): Lưu kho ảnh Google Drive (`1aNga2BW7cRyI6lZLrmLferHiR6JwaO3m`) vào `startup.md` và `nhan-vien-fanpage.md`.
- `v1.1` (2026-12-23): Bổ sung agent chuyên trách `.agents/agents/nhan-vien-fanpage.md` và kết nối Google Sheet *"fanpage Du Lich Quang Binh"* (`Quy_tac`, `Kho_y_tuong_bo_sung`).
- `v1.0` (2026-12-23): Hoàn thiện từ phản hồi trực tiếp của chủ kênh và 2 bài mẫu đầy đủ (`bai-dang-fanpage-1.txt` điện gió B&T Lệ Thủy, `bai-dang-fanpage-2.txt` danh sách quán ăn Đồng Hới – Phong Nha).
- `v0.1` (2026-12-23): Bản nháp đầu tiên.
