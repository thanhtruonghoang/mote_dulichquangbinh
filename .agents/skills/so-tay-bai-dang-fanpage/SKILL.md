---
name: so-tay-bai-dang-fanpage
description: >-
  Quy trình chuẩn và danh sách tự kiểm trước khi nộp bài cho Fanpage Du Lịch Quảng Bình
  (viết caption + bộ ảnh lướt tối đa 6 trang từ Google Sheet và kho ảnh Google Drive).
  Dùng skill này mỗi khi lên bài mới, chạy nháp hoặc biên tập bài đăng hoàn chỉnh cho
  Fanpage Du Lịch Quảng Bình.
---

# Sổ tay bài đăng Fanpage — Du Lịch Quảng Bình

> **Phiên bản:** `v1.0` (2026-12-24) — Rút kinh nghiệm trực tiếp từ bài đầu tiên (`2026-12-24-noel-checkin-dong-hoi`) và phản hồi của chủ kênh.
> **Lưu ý quan trọng:** Đây là **tài liệu sống** — **chủ kênh sẽ tiếp tục cập nhật, bổ sung quy tắc mới sau**. Đầu mỗi lần làm bài, luôn đọc phiên bản hiện tại của file này cùng `startup.md` và `brand-guide.md`.

---

## Các nguồn cố định cần đọc

- `startup.md` & `brand-guide.md` trong `/Users/hoangthanhtruong/Downloads/PROJECT/Fanpage-du-lich-quang-binh/`
- 2 bài mẫu: `bai-dang-fanpage-1.txt` (review điểm đến) và `bai-dang-fanpage-2.txt` (danh sách quán ăn)
- Tài sản thương hiệu: `Logo-du-lich-quang-binh.png` và `Ảnh của chủ kênh.png`
- **Google Sheet** (*"fanpage Du Lich Quang Binh"*): ID `109_PX5ARmeOlhhJg6me22vzmYpGD-XV8kpDQtpTH1-8` (tab `Quy_tac` và `Kho_y_tuong_bo_sung`)
- **Kho ảnh Google Drive** (*`Anh_Du_Lich_QB`*): Folder ID `1aNga2BW7cRyI6lZLrmLferHiR6JwaO3m`

---

## Các bước làm bài chuẩn

### Bước 1 — Lấy dữ liệu & chọn ý tưởng
1. Đọc toàn bộ dữ liệu từ Google Sheet (`gsheets readonly read-all 109_PX5ARmeOlhhJg6me22vzmYpGD-XV8kpDQtpTH1-8`) và danh sách file kho ảnh Drive (`gdrive readonly ls 1aNga2BW7cRyI6lZLrmLferHiR6JwaO3m --max 100`).
   - Nếu không truy cập được internet/Google: **dừng lại yêu cầu chủ kênh dán nội dung hoặc gửi file CSV/Excel**, tuyệt đối không đoán mò.
2. Kiểm tra tab **`Kho_y_tuong_bo_sung`**: ưu tiên chọn dòng có `Da_Dung_Chua = "Chưa"` và `Muc_Do_Uu_Tien = "Cao"` trước.
3. Đối chiếu `Tuyen_Noi_Dung` của ý tưởng đó với tab **`Quy_tac`** (`Q&A` 35%, `RV` 30%, `KN` 25%, `TT` 10%) để bám đúng **Mục tiêu chính**, **Cấu trúc bài viết** và **Quy tắc ảnh / Visual**.
4. Nếu tab `Kho_y_tuong_bo_sung` không còn dòng `"Chưa"`: tự đề xuất chủ đề mới bám đúng **Tỷ lệ (%)** ở tab `Quy_tac` và 3 nỗi lo trọng tâm (*chỗ ăn ngon, chỗ nghỉ ven biển, chỗ đẹp chụp hình*).

### Bước 2 — Kiểm chứng thông tin & lọc an toàn nội dung
1. Kiểm chứng thông tin công khai (giờ mở cửa, sự kiện, địa chỉ, thời tiết...) qua `search_web` hoặc dữ liệu chủ kênh cung cấp. **Cấm bịa** SĐT, địa chỉ, link Maps, giá cả hay giờ mở cửa.
2. Ghi lại danh sách **nguồn kiểm chứng** và **những điểm dễ thay đổi** để chủ kênh tự rà lại lần cuối trước khi đăng.
3. Kiểm tra quy tắc đỏ về an toàn:
   - Không kết luận so sánh hay cạnh tranh không lành mạnh (không hạ bệ quán/đơn vị cụ thể).
   - **Nếu bài có yếu tố tiêu cực hoặc có nguy cơ ảnh hưởng tới cá nhân/tập thể:** gắn nhãn `[CẦN DUYỆT ĐẶC BIỆT - NHẠY CẢM]`, nêu rõ rủi ro và **chuyển thẳng về `ban-nhap/`**, tuyệt đối không đặt trong `bai-dang/`.
4. Địa danh hành chính: nếu có sự khác nhau giữa tên quen thuộc và tên mới sau sáp nhập mà chưa có quy định mới từ chủ kênh, ưu tiên dùng tên quen thuộc + tên đường cụ thể và ghi chú lại ở phần nội bộ để chủ kênh cân nhắc.

### Bước 3 — Viết `caption.md`
1. **Tiêu đề (Title):** có thể giật tít nhưng **chỉ ở title**, phải nói thẳng vấn đề.
2. **Giọng văn:** `mình` – `Cả nhà`, người bản địa chân thành, khách quan (nêu cả ưu & nhược), đi thẳng theo khung *Vấn đề → Giải pháp → Nên chọn → Bỏ gì*, không PR/quảng cáo trá hình.
3. **Mở bài tuyến `Q&A`:** có thể mở bằng câu hỏi đặt tình huống tự nhiên kiểu *"Có bạn vừa nhắn hỏi mình..."* (đã được chủ kênh duyệt từ bài đầu tiên).
4. **Độ dài:** có thể đủ ý để đọc độc lập (nhưng giữ câu văn gọn, dễ đọc, cắt từ thừa sáo rỗng).
5. **Emoji & Hashtag:** hạn chế tối đa emoji (nhìn rất "AI"). Gắn hashtag linh hoạt theo nội dung bài để tăng tương tác & lượt xem.
6. **Kết bài:** câu hỏi mở hoặc lựa chọn A/B/C kéo bình luận đúng tinh thần *"Khách hỏi, khách đáp"*.
7. **Phần thông tin nội bộ đầu file `caption.md`:** ghi mã tuyến, trạng thái duyệt, dòng Sheet đã chọn, danh sách file ảnh/ID Drive đã dùng, font chữ thực tế đã dùng, nguồn dữ kiện và checklist điểm chủ kênh cần tự kiểm lại trước khi đăng.

### Bước 4 — Chọn ảnh & thiết kế bộ ảnh lướt (tối đa 6 trang)
1. **Thứ tự ưu tiên hình ảnh (bắt buộc):**
   1. **Ảnh thật** từ kho Google Drive (`Anh_Du_Lich_QB`) — tải bằng **File ID**, mở xem kiểm tra chất lượng trước khi dùng, **loại bỏ ảnh có watermark, logo bên thứ ba hoặc ảnh 3D render giả**.
   2. **Ảnh thẻ chữ** (quote card / infographic sạch) — chỉ dùng khi khó tìm ảnh thật tương ứng.
   3. **Ảnh AI tạo** — chỉ dùng cho **cảnh hoặc hoạt động chung chung** không cần thể hiện đúng một địa điểm cụ thể. **Tuyệt đối không** tạo ảnh AI giả làm ảnh thật của quán ăn/địa danh cụ thể.
2. **Minh bạch nguồn ảnh:** Nếu dùng ảnh tư liệu chung (không chụp đúng sự kiện/ngày đăng), ảnh phế tích dễ nhầm, hoặc ảnh minh họa AI → ghi chú rõ ngay trên ảnh hoặc trong `caption.md`.
3. **Mật độ chữ trên slide (bài học quan trọng nhất từ bài #1):**
   - **Rút gọn text tối đa** — mỗi slide chỉ giữ **ý chính / từ khóa / điểm quan trọng nhất** để người đọc lướt nhanh trên điện thoại.
   - Các đoạn giải thích dài, lưu ý chi tiết hoặc bối cảnh phụ → **đẩy hết xuống caption**, không nhồi lên ảnh.
4. **Quy cách hình ảnh:**
   - Số trang: **tối đa 6 slide** (`slide-01.png` ... `slide-06.png`).
   - Kích thước: `1080×1350px` (4:5), gắn logo `Logo-du-lich-quang-binh.png` gọn, tinh tế.
   - Màu sắc: màu lõi `#248758`, `#1F648B`, `#FFFFFF` (có thể phối thêm màu phụ hài hòa theo dịp/chủ đề nhưng không lấn át nhận diện chính).
   - Font chữ: phong cách **sans-serif hình học sạch gọn** — ưu tiên **`Montserrat`** nếu máy có sẵn; nếu chưa cài thì dùng **`SVN-Poppins`** (đầy đủ dấu tiếng Việt) và giữ thống nhất xuyên suốt cả bộ slide.

### Bước 5 — Mở xem kiểm tra trực quan từng slide
- Dùng `read_file` mở **từng file `slide-*.png`** sau khi render xong.
- Soát kỹ: dấu tiếng Việt, lỗi chính tả, tràn lề, chồng logo, độ tương phản chữ/nền, mức độ thoáng (không nhồi chữ), và có đường sọc/mép lỗi nào không. Có lỗi → sửa và render lại rồi mở kiểm lại lần nữa.
- Dọn sạch ảnh tạm không dùng đến; giữ đúng ảnh thật đã dùng trong thư mục `assets-used/` (nếu cần lưu vết).

### Bước 6 — Đóng gói & bàn giao chờ duyệt
1. Lưu trọn gói vào:
   - Bài thường: `/Users/hoangthanhtruong/Downloads/PROJECT/Fanpage-du-lich-quang-binh/bai-dang/<YYYY-MM-DD>-<slug>/`
   - Bài nhạy cảm/tiêu cực: `/Users/hoangthanhtruong/Downloads/PROJECT/Fanpage-du-lich-quang-binh/ban-nhap/<YYYY-MM-DD>-<slug>/`
2. **Không tự đăng lên Fanpage.**
3. **Không tự đổi `Da_Dung_Chua` thành `"Đã dùng"` trên Google Sheet** cho đến khi chủ kênh duyệt bài hoặc yêu cầu cập nhật.
4. **Không sửa hoặc xóa** file gốc trong thư mục dự án.
5. Trả lời ngắn gọn kèm: đường dẫn các file đã xuất, toàn văn caption để copy/duyệt nhanh, danh sách ảnh Drive/font đã dùng, và các điểm chủ kênh cần tự kiểm lại.

---

## Danh sách tự kiểm trước khi nộp (Checklist)

### A. Quy trình & Dữ kiện
- [ ] Đã đọc Google Sheet (`Quy_tac`, `Kho_y_tuong_bo_sung`) và kho ảnh Drive thực tế?
- [ ] Chọn đúng dòng `Da_Dung_Chua = "Chưa"`, ưu tiên `Muc_Do_Uu_Tien = "Cao"`?
- [ ] Đúng mã tuyến (`Q&A` / `RV` / `KN` / `TT`), mục tiêu và cấu trúc trong `Quy_tac`?
- [ ] Không bịa SĐT, địa chỉ, link Maps, giá vé hay giờ mở cửa?
- [ ] Đã liệt kê nguồn kiểm chứng và các điểm cần chủ kênh tự rà lại trước khi đăng?

### B. Giọng văn & An toàn nội dung
- [ ] Đúng xưng hô `mình` – `Cả nhà`, giọng bản địa thực tế, không mùi PR/quảng cáo trá hình?
- [ ] Title nói thẳng vấn đề? Kết bài có câu hỏi mở / A-B-C kéo bình luận?
- [ ] Hạn chế tối đa emoji (không rải emoji kiểu AI)?
- [ ] Hashtag linh hoạt đúng chủ đề bài?
- [ ] Không kết luận so sánh hay cạnh tranh không lành mạnh?
- [ ] Không có nội dung tiêu cực / nhạy cảm ảnh hưởng cá nhân hay tập thể *(nếu có → đã gắn nhãn `[CẦN DUYỆT ĐẶC BIỆT - NHẠY CẢM]` và chuyển về `ban-nhap/`)*?

### C. Bộ ảnh lướt (≤ 6 trang)
- [ ] Số lượng ≤ 6 trang, kích thước chuẩn `1080×1350px` (4:5)?
- [ ] Đúng thứ tự ưu tiên ảnh: **Ảnh thật (Drive) → Ảnh thẻ chữ → Ảnh AI tạo** *(không dùng ảnh AI giả địa điểm cụ thể)*?
- [ ] Ảnh Drive đã kiểm tra **không dính watermark, logo lạ, 3D render giả**?
- [ ] **Chữ trên mỗi slide đã rút gọn** — chỉ giữ ý chính/quan trọng nhất, dễ lướt nhanh trên điện thoại?
- [ ] Đúng màu thương hiệu (`#248758`, `#1F648B`, `#FFFFFF` + màu phụ hài hòa), có gắn logo chuẩn, font đồng nhất (`Montserrat` hoặc `SVN-Poppins`)?
- [ ] Đã mở xem trực tiếp **tất cả** `slide-*.png`: không lỗi dấu tiếng Việt, không tràn/chồng chữ, độ tương phản rõ ràng?

### D. Đóng gói & Bàn giao
- [ ] Lưu đúng thư mục `bai-dang/` (hoặc `ban-nhap/`), đã dọn file ảnh tạm thừa?
- [ ] Chưa tự đăng bài, chưa sửa/xóa file gốc, chưa tự cập nhật `Da_Dung_Chua` trên Sheet khi chưa được duyệt?

---

## Nhật ký cập nhật *(chủ kênh sẽ bổ sung thêm sau)*

- **`v1.0` (2026-12-24):** Khởi tạo từ bài thực tế đầu tiên (`2026-12-24-noel-checkin-dong-hoi`) và góp ý trực tiếp của chủ kênh:
  - Giữ phong cách caption, giọng văn & mở bài Q&A hiện tại.
  - **Rút gọn text trên slide**, chỉ để nội dung quan trọng nhất.
  - Font linh hoạt theo phong cách sans-serif hình học sạch gọn (`Montserrat` hoặc `SVN-Poppins`).
  - Thứ tự ưu tiên ảnh: **Ảnh thật (Drive) → Ảnh thẻ chữ → Ảnh AI tạo** *(chỉ cho cảnh/hoạt động chung)*.
  - Giữ nguyên quy trình đóng gói `bai-dang/` vs `ban-nhap/`, lọc watermark, ghi chú minh bạch và chờ duyệt trước khi cập nhật Sheet.
- *Các quy tắc mới, ngoại lệ, mẫu slide chuẩn hoặc góp ý từ những bài sau sẽ được ghi nối tiếp tại đây.*
