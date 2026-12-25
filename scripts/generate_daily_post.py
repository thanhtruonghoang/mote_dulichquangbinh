#!/usr/bin/env python3
"""Generate a brand-aligned daily post (caption.md + slide-*.png) via Gemini API.

Designed to run headlessly on GitHub Actions (ubuntu-latest) using GEMINI_API_KEY
and Pillow, while honoring brand-guide.md and so-tay-bai-dang-fanpage/SKILL.md:
- Scans existing posts in bai-dang/ (and ban-nhap/) to prevent duplicate topics.
- Rotates across 4 content pillars matching target weights:
  Q&A (35%), RV (30%), KN (25%), TT (10%).
- Generates realistic, non-PR, local-voice Vietnamese copy (minimal emoji,
  zero fabricated phone numbers/addresses/prices/Maps links).
- Renders up to 6 crisp 1080x1350 carousel slides in the brand palette
  (#248758, #1F648B, #FFFFFF) with concise text and Logo-du-lich-quang-binh.png.
"""

from __future__ import annotations

import argparse
import io
import json
import os
import random
import re
import sys
import time
import unicodedata
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from common import (
    DRAFTS_DIR,
    POSTS_DIR,
    PROJECT_ROOT,
    http_json,
    load_env_file,
    require_env,
)

DEFAULT_GEMINI_MODEL = "gemini-3.5-flash-lite"
DEFAULT_FALLBACK_MODELS = [
    "gemini-3.5-flash-lite",
    "gemini-3-flash-preview",
    "gemini-2.5-flash-lite",
]
TRANSIENT_HTTP_MARKERS = ("HTTP 429", "HTTP 500", "HTTP 502", "HTTP 503", "HTTP 504", "Lỗi kết nối")
RETRY_DELAYS_SEC = (0, 6, 15)
VN_TZ = timezone(timedelta(hours=7))

PILLARS: Dict[str, Dict[str, Any]] = {
    "Q&A": {
        "name": "Hỏi đáp cộng đồng",
        "badge": "HỎI ĐÁP CỘNG ĐỒNG",
        "weight": 0.35,
        "goal": 'Kéo bình luận, giữ chất "Khách hỏi, khách đáp"',
        "structure": "Mở bằng 1 câu hỏi thật/gần gũi từ khách -> Khơi gợi 2-3 góc nhìn khách quan -> Hỏi ngược lại Cả nhà (lựa chọn A/B/C).",
    },
    "RV": {
        "name": "Review / Gợi ý địa điểm",
        "badge": "GỢI Ý THỰC TẾ",
        "weight": 0.30,
        "goal": "Xây uy tín bản địa, giúp khách chọn đúng nơi theo gu",
        "structure": "Nêu nhu cầu cụ thể (gia đình, tự túc lái xe, nhóm bạn...) -> Gợi ý 2-3 lựa chọn/kiểu khu vực kèm ưu và nhược thật -> Lưu ý chi phí/đậu xe/thời điểm.",
    },
    "KN": {
        "name": "Kinh nghiệm & Lịch trình",
        "badge": "KINH NGHIỆM THỰC TẾ",
        "weight": 0.25,
        "goal": "Tạo giá trị lưu bài (Save/Share)",
        "structure": "Vấn đề hay gặp -> 3-5 mẹo thực chiến ngắn gọn -> Nên làm gì & nên bỏ gì.",
    },
    "TT": {
        "name": "Tương tác / Tin nhanh",
        "badge": "GÓC NHÌN HÔM NAY",
        "weight": 0.10,
        "goal": "Hâm nóng tương tác tự nhiên theo ngày/mùa",
        "structure": "Gợi không khí mùa/cuối tuần ở Quảng Bình thật ngắn gọn -> Chia sẻ 1 góc chill/lưu ý nhỏ -> Kêu gọi Cả nhà điểm danh/bình luận.",
    },
}

# Brand palette matching Logo-du-lich-quang-binh.png
COLOR_GREEN = (36, 135, 88)       # #248758
COLOR_BLUE = (31, 100, 139)       # #1F648B
COLOR_DARK = (16, 48, 66)         # deep slate-blue for headings
COLOR_TEXT = (40, 56, 66)         # clean readable body
COLOR_MUTED = (95, 115, 125)
COLOR_BG_LIGHT = (244, 248, 246)  # #F4F8F6
COLOR_WHITE = (255, 255, 255)
COLOR_GOLD = (226, 179, 90)       # #E2B35A
COLOR_CORAL = (181, 56, 59)       # #B5383B
COLOR_GREEN_SOFT = (232, 246, 239)
COLOR_BLUE_SOFT = (231, 242, 249)
COLOR_CORAL_SOFT = (251, 236, 236)
COLOR_GOLD_SOFT = (253, 247, 231)

SLIDE_W = 1080
SLIDE_H = 1350


def slugify_vi(text: str) -> str:
    """Convert Vietnamese text to a clean lowercase ASCII kebab-case slug."""
    normalized = text.replace("đ", "d").replace("Đ", "D")
    normalized = unicodedata.normalize("NFKD", normalized)
    ascii_str = normalized.encode("ascii", "ignore").decode("ascii").lower()
    ascii_str = re.sub(r"[^a-z0-9]+", "-", ascii_str).strip("-")
    parts = [p for p in ascii_str.split("-") if p]
    return "-".join(parts[:8]) or "bai-viet-quang-binh"


def collect_existing_posts() -> List[Dict[str, str]]:
    """Collect metadata of all existing posts in bai-dang/ and ban-nhap/."""
    records: List[Dict[str, str]] = []
    for root in (POSTS_DIR, DRAFTS_DIR):
        if not root.is_dir():
            continue
        for child in sorted(root.iterdir()):
            if not child.is_dir():
                continue
            caption_file = child / "caption.md"
            title = ""
            pillar = ""
            if caption_file.is_file():
                content = caption_file.read_text(encoding="utf-8", errors="replace")
                m_pillar = re.search(r"Mã tuyến:\**\s*`?(Q&A|RV|KN|TT)`?", content)
                if m_pillar:
                    pillar = m_pillar.group(1)
                m_title = re.search(r"^##\s+Tiêu đề.*?\n+\s*(.+)$", content, flags=re.MULTILINE)
                if m_title:
                    title = m_title.group(1).strip()
                if not title:
                    m_h1 = re.search(r"^#\s+(.+)$", content, flags=re.MULTILINE)
                    if m_h1:
                        title = m_h1.group(1).strip()
            records.append(
                {
                    "folder": f"{root.name}/{child.name}",
                    "slug": child.name,
                    "title": title,
                    "pillar": pillar,
                }
            )
    return records


def choose_pillar(existing: List[Dict[str, str]], forced: Optional[str] = None) -> str:
    """Choose 1 of 4 pillars using deficit-aware weighted rotation."""
    if forced:
        if forced not in PILLARS:
            raise ValueError(f"Mã tuyến không hợp lệ: {forced}. Chỉ chấp nhận: {list(PILLARS)}")
        return forced

    counts = {code: 0 for code in PILLARS}
    total = 0
    for rec in existing:
        p = rec.get("pillar", "")
        if p in counts:
            counts[p] += 1
            total += 1

    # Blend target weight with current deficit so long-run ratios stay close to 35/30/25/10.
    scores: Dict[str, float] = {}
    for code, meta in PILLARS.items():
        target = float(meta["weight"])
        actual = (counts[code] / total) if total > 0 else 0.0
        deficit = max(0.0, target - actual)
        scores[code] = max(0.02, target + deficit * 2.0)

    codes = list(scores.keys())
    weights = [scores[c] for c in codes]
    return random.choices(codes, weights=weights, k=1)[0]


def read_optional_excerpt(path: Path, max_chars: int = 2400) -> str:
    if not path.is_file():
        return ""
    text = path.read_text(encoding="utf-8", errors="replace").strip()
    return text[:max_chars]


def build_prompt(today_vn: datetime, pillar: str, existing: List[Dict[str, str]]) -> str:
    meta = PILLARS[pillar]
    existing_lines = "\n".join(
        f"- {r['slug']} | Tuyến: {r['pillar'] or '?'} | Tiêu đề: {r['title'] or '(chưa rõ)'}"
        for r in existing
    ) or "- (Chưa có bài cũ nào)"

    sample_1 = read_optional_excerpt(PROJECT_ROOT / "bai-dang-fanpage-1.txt", 1800)
    brand_guide = read_optional_excerpt(PROJECT_ROOT / "brand-guide.md", 3200)
    date_label = today_vn.strftime("%d/%m/%Y")
    month = today_vn.month

    if month in (11, 12, 1, 2):
        season_hint = "mùa lạnh / cuối năm (trời se lạnh, gió Đông Bắc, không hợp tắm biển sáng sớm, hợp ăn nóng, tham quan hang động, cafe ấm, dạo phố)"
    elif month in (3, 4, 5):
        season_hint = "mùa đẹp nắng dịu đầu hè (hợp biển Nhật Lệ, Bảo Ninh, đồi cát, Phong Nha, tránh nắng trưa gắt)"
    elif month in (6, 7, 8):
        season_hint = "mùa hè nắng gió Lào đặc trưng (nắng gắt giữa trưa, rất hợp tắm biển sáng sớm/chiều muộn, suối Moọc/sông Chày, đồ mát giải nhiệt)"
    else:
        season_hint = "mùa thu giao mùa mưa miền Trung (nhắc kiểm tra dự báo thời tiết/mưa trước khi đi hang động hay ra biển)"

    return f"""Bạn là biên tập viên bản địa của Fanpage **Du Lịch Quảng Bình** (Slogan: "Khách hỏi, khách đáp. Nói không với quảng cáo, PR.").

Hôm nay là ngày **{date_label}** (tháng {month}, gợi ý bối cảnh thời tiết theo mùa: {season_hint}).
Tuyến nội dung được giao hôm nay: **`{pillar}` — {meta['name']}** (mục tiêu: {meta['goal']}).
Cấu trúc tuyến bắt buộc: {meta['structure']}

### TÀI LIỆU THƯƠNG HIỆU TÓM TẮT
{brand_guide}

### BÀI MẪU ĐÚNG GIỌNG VĂN CỦA CHỦ KÊNH (học nhịp câu, không chép lại nội dung)
{sample_1}

### CÁC BÀI ĐÃ CÓ (TUYỆT ĐỐI KHÔNG TRÙNG CHỦ ĐỀ HOẶC GÓC NHÌN)
{existing_lines}

### LUẬT BẮT BUỘC (VI PHẠM LÀ HỎNG)
1. **Không đoán mò, không bịa dữ kiện:** TUYỆT ĐỐI KHÔNG tự bịa số điện thoại, số nhà cụ thể nếu không chắc chắn 100%, không bịa link Google Maps, không bịa giá vé chính xác theo đồng, không bịa giờ mở cửa chi tiết hay tên sự kiện có ngày giờ cụ thể chưa kiểm chứng. Với tuyến `RV`, hãy tập trung review **khu vực / trải nghiệm / loại món / loại lưu trú ven biển / khung giờ / chỗ đậu xe / ưu-nhược** hoặc những địa danh du lịch nổi tiếng đã xác thực của Quảng Bình (biển Nhật Lệ, Bảo Ninh, đồi cát Quang Phú, bãi đá Nhảy, cầu Nhật Lệ, Quảng Bình Quan, thành cổ Đồng Hới, nhà thờ Tam Tòa cũ/mới, động Phong Nha, động Thiên Đường, suối nước Moọc, sông Chày – hang Tối, điện gió B&T Lệ Thủy, chợ Đồng Hới...).
2. **Giọng văn & xưng hô:** Xưng `mình` – gọi người đọc `Cả nhà`. Ngắn gọn, đi thẳng vấn đề theo khung *Vấn đề → Giải pháp → Nên chọn → Bỏ gì*. Có cả ưu và nhược thật thà. Không mùi PR, không sáo rỗng, **KHÔNG dùng emoji** (0 emoji càng tốt).
3. **Title:** Có thể giật tít nhẹ nhưng chỉ ở `title`, nêu thẳng vấn đề.
4. **An toàn pháp lý & đạo đức:** Không hạ bệ, không so sánh cạnh tranh không lành mạnh, không cáo buộc "chặt chém / lừa đảo" đối với bất kỳ quán hay cá nhân/tập thể cụ thể nào. Nếu chủ đề nhạy cảm/tiêu cực ảnh hưởng cá nhân hoặc tập thể, đặt `"safety_flag": true`.
5. **Đối tượng trọng tâm:** Tự túc lái xe, gia đình, nhóm bạn; 18–45 tuổi; Hà Tĩnh trở ra miền Bắc; chi tiêu trung bình. Ưu tiên giải quyết 3 nỗi lo: **chỗ ăn ngon**, **chỗ nghỉ ven biển**, **chỗ đẹp chụp hình**.
6. **SỐ LƯỢNG SLIDE & RÚT GỌN TEXT TRÊN SLIDE:**
   - **ƯU TIÊN MẶC ĐỊNH ĐÚNG 3 SLIDE** (`cover` + 1 slide nội dung `point` hoặc `compare` + `closing`).
   - Chỉ tăng lên **4, 5 hoặc tối đa 6 slide** khi bài thật sự có nhiều ý độc lập cần tách riêng cho dễ đọc (tuyệt đối không quá 6 slide).
   - Mỗi slide chỉ giữ ý chính/từ khóa cực gọn vì chữ sẽ được lồng trực tiếp lên trên nền ảnh thật:
     - `heading`: tối đa 8 từ
     - `bullets`: 2–4 ý, mỗi ý tối đa 12 từ
     - `note`: tối đa 12 từ (hoặc chuỗi rỗng)
     - Giải thích chi tiết đẩy hết xuống `caption`.

### ĐỊNH DẠNG JSON ĐẦU RA (TRẢ VỀ ĐÚNG JSON THUẦN, KHÔNG BỌC MARKDOWN)
{{
  "pillar": "{pillar}",
  "slug": "chu-de-ngan-gon-khong-dau",
  "title": "TIÊU ĐỀ IN HOA ĐI THẲNG VÀO VẤN ĐỀ",
  "image_keywords": ["tu-khoa-dia-diem-1", "tu-khoa-2"],
  "caption": "Toàn văn caption Facebook (mở đầu bằng title, ngắt đoạn thoáng, kết bằng câu hỏi mở A/B/C, cuối cùng là 5-7 hashtag CamelCase không dấu phù hợp nội dung).",
  "safety_flag": false,
  "safety_reason": "",
  "verify_notes": [
    "Điểm 1 chủ kênh nên rà lại trước khi đăng",
    "Điểm 2 chủ kênh nên rà lại trước khi đăng"
  ],
  "slides": [
    {{
      "type": "cover",
      "tag": "TAG NGẮN",
      "heading": "TIÊU ĐỀ BÌA GỌN",
      "subtitle": "1 câu phụ thật ngắn (tối đa 14 từ)",
      "bullets": [],
      "note": ""
    }},
    {{
      "type": "compare",
      "tag": "TRỌNG TÂM",
      "heading": "Nên chọn gì, nên bỏ gì?",
      "subtitle": "",
      "left_title": "NÊN CHỌN",
      "left_items": ["Ý gọn 1", "Ý gọn 2", "Ý gọn 3"],
      "right_title": "NÊN BỎ / TRÁNH",
      "right_items": ["Ý gọn 1", "Ý gọn 2"],
      "note": "Lưu ý nhỏ nếu cần"
    }},
    {{
      "type": "closing",
      "tag": "ĐẾN LƯỢT CẢ NHÀ",
      "heading": "Câu hỏi ngắn kéo bình luận?",
      "subtitle": "",
      "options": [
        {{"key": "A", "label": "Phương án A ngắn", "desc": "Mô tả 4-7 từ"}},
        {{"key": "B", "label": "Phương án B ngắn", "desc": "Mô tả 4-7 từ"}},
        {{"key": "C", "label": "Phương án C ngắn", "desc": "Mô tả 4-7 từ"}}
      ],
      "note": "Chia sẻ thêm góc nhìn của bạn bên dưới nhé."
    }}
  ]
}}

Đảm bảo `slides` bắt đầu bằng `type: "cover"`, kết thúc bằng `type: "closing"`. **Ưu tiên đúng 3 phần tử**; chỉ dùng 4, 5 hoặc tối đa 6 phần tử khi nội dung thực sự cần."""


def _candidate_models(primary_model: str) -> List[str]:
    """Build ordered deduplicated list of Gemini models to try."""
    raw_extra = os.environ.get("GEMINI_FALLBACK_MODELS", "").strip()
    extra = [m.strip() for m in raw_extra.split(",") if m.strip()] if raw_extra else DEFAULT_FALLBACK_MODELS
    ordered: List[str] = []
    for name in [primary_model, *extra]:
        if name and name not in ordered:
            ordered.append(name)
    return ordered


def call_gemini_json(api_key: str, model: str, prompt: str) -> Tuple[Dict[str, Any], str]:
    """Call Gemini generateContent REST API with retry/backoff and model fallback."""
    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {
            "temperature": 0.7,
            "responseMimeType": "application/json",
        },
    }
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")

    candidates_models = _candidate_models(model)
    last_error: Optional[Exception] = None
    res: Optional[Dict[str, Any]] = None
    winning_model = model

    for idx_m, current_model in enumerate(candidates_models):
        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/{current_model}:generateContent"
            f"?key={api_key}"
        )
        for attempt, delay in enumerate(RETRY_DELAYS_SEC, start=1):
            if delay > 0:
                print(
                    f"Model {current_model} tạm quá tải — chờ {delay}s rồi thử lại (lần {attempt}/{len(RETRY_DELAYS_SEC)})...",
                    file=sys.stderr,
                )
                time.sleep(delay)
            try:
                res = http_json(
                    url,
                    method="POST",
                    data=body,
                    headers={"Content-Type": "application/json; charset=utf-8"},
                    timeout=90,
                    redact_secrets=[api_key],
                )
                winning_model = current_model
                break
            except RuntimeError as exc:
                last_error = exc
                msg = str(exc)
                if "HTTP 404" in msg:
                    print(
                        f"Model {current_model} trả HTTP 404 — chuyển sang model dự phòng...",
                        file=sys.stderr,
                    )
                    break
                if any(marker in msg for marker in TRANSIENT_HTTP_MARKERS) and attempt < len(RETRY_DELAYS_SEC):
                    continue
                if any(marker in msg for marker in TRANSIENT_HTTP_MARKERS) and idx_m < len(candidates_models) - 1:
                    print(
                        f"Model {current_model} vẫn quá tải sau {attempt} lần thử — chuyển sang model dự phòng...",
                        file=sys.stderr,
                    )
                    break
                raise
        if res is not None:
            break

    if res is None:
        raise last_error or RuntimeError("Không gọi được model Gemini nào.")

    if winning_model != model:
        print(f"Đã chuyển sang model dự phòng thành công: {winning_model}")

    candidates = res.get("candidates") or []
    if not candidates:
        raise RuntimeError(f"Gemini API không trả về candidates: {res}")

    parts = candidates[0].get("content", {}).get("parts") or []
    raw_text = "".join(str(p.get("text", "")) for p in parts).strip()
    if raw_text.startswith("```"):
        raw_text = re.sub(r"^```(?:json)?\s*", "", raw_text)
        raw_text = re.sub(r"\s*```$", "", raw_text)

    try:
        data = json.loads(raw_text)
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"Không parse được JSON từ Gemini: {exc}\nRaw: {raw_text[:500]}") from exc

    for key in ("title", "caption", "slides"):
        if not data.get(key):
            raise RuntimeError(f"JSON từ Gemini thiếu trường bắt buộc '{key}'.")
    if not isinstance(data["slides"], list) or len(data["slides"]) == 0:
        raise RuntimeError("JSON từ Gemini có 'slides' không hợp lệ.")
    data["slides"] = data["slides"][:6]
    return data, winning_model


def _find_font_file(weight: str) -> Optional[str]:
    """Locate a Vietnamese-capable clean sans-serif TTF/OTF font on Linux or macOS."""
    search_dirs = [
        PROJECT_ROOT / "scripts" / "fonts",
        Path("/usr/share/fonts"),
        Path("/usr/local/share/fonts"),
        Path.home() / "Library" / "Fonts",
        Path("/Library/Fonts"),
    ]
    if weight == "black":
        patterns = [
            "BeVietnamPro-ExtraBold",
            "Montserrat-ExtraBold",
            "Montserrat-Black",
            "SVN-Poppins-Black",
            "SVN-Poppins-ExtraBold",
            "SVN-Poppins-Bold",
            "Roboto-Black",
            "Roboto-Bold",
            "NotoSans-Bold",
            "DejaVuSans-Bold",
        ]
    elif weight == "bold":
        patterns = [
            "BeVietnamPro-Bold",
            "Montserrat-Bold",
            "SVN-Poppins-Bold",
            "Roboto-Bold",
            "NotoSans-Bold",
            "LiberationSans-Bold",
            "DejaVuSans-Bold",
        ]
    elif weight == "semibold":
        patterns = [
            "BeVietnamPro-SemiBold",
            "Montserrat-SemiBold",
            "SVN-Poppins-SemiBold",
            "BeVietnamPro-Medium",
            "Roboto-Medium",
            "NotoSans-Bold",
            "DejaVuSans-Bold",
        ]
    else:
        patterns = [
            "BeVietnamPro-Regular",
            "Montserrat-Regular",
            "SVN-Poppins-Regular",
            "BeVietnamPro-Medium",
            "Roboto-Regular",
            "NotoSans-Regular",
            "LiberationSans-Regular",
            "DejaVuSans",
        ]

    available: List[Path] = []
    for base in search_dirs:
        if base.is_dir():
            for ext in ("*.ttf", "*.otf"):
                available.extend(base.rglob(ext))

    lower_map = [(p.stem.lower(), p) for p in available]
    for pat in patterns:
        pat_l = pat.lower()
        for stem, path in lower_map:
            if stem == pat_l:
                return str(path)
        for stem, path in lower_map:
            if pat_l in stem:
                return str(path)

    # Fallback: pick any Noto/DejaVu/Roboto TTF
    for stem, path in lower_map:
        if any(k in stem for k in ("notosans", "bevietnam", "poppins", "dejavusans", "roboto")):
            return str(path)
    return None


def _normalize_text_for_match(text: str) -> str:
    """Lowercase ASCII text without Vietnamese diacritics for fuzzy matching."""
    s = text.replace("đ", "d").replace("Đ", "D")
    s = unicodedata.normalize("NFKD", s)
    s = s.encode("ascii", "ignore").decode("ascii").lower()
    s = re.sub(r"[^a-z0-9]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


_VI_STOP_WORDS = {
    "anh", "ai", "an", "ban", "bao", "bi", "binh", "bo", "cac", "cai", "can", "cap",
    "cho", "chon", "chu", "chua", "chuyen", "co", "cua", "cung", "da", "dang", "danh",
    "day", "de", "den", "di", "dia", "diem", "dieu", "du", "duoc", "gi", "gio", "goi",
    "hay", "het", "hien", "hon", "hop", "it", "khi", "khong", "khu", "la", "lai", "lam",
    "len", "lich", "lo", "luon", "luu", "ma", "may", "minh", "moi", "mot", "mua", "muon",
    "nay", "nen", "neu", "ngay", "nghe", "nghi", "nguoi", "nha", "nhieu", "nhu", "nhung",
    "noi", "nuoc", "o", "phai", "phong", "qua", "quan", "quang", "ra", "rat", "roi",
    "sang", "sao", "se", "so", "su", "tai", "tam", "tat", "thang", "thay", "theo", "thi",
    "thich", "thoi", "thu", "tich", "tien", "tinh", "toi", "tot", "tren", "trong", "truc",
    "tu", "va", "vao", "ve", "vi", "viec", "vua", "xem", "xuong",
    "jpg", "jpeg", "png", "webp", "image", "file", "img",
}


def _extract_drive_file_id(raw_url: str) -> str:
    if not raw_url:
        return ""
    m = re.search(r"/d/([a-zA-Z0-9_-]{15,})", raw_url)
    if m:
        return m.group(1)
    m = re.search(r"[?&]id=([a-zA-Z0-9_-]{15,})", raw_url)
    if m:
        return m.group(1)
    return ""


def _build_drive_download_urls(item: Dict[str, Any], file_id: str) -> List[str]:
    urls: List[str] = []
    for key in ("downloadUrl", "download_url", "directUrl", "direct_url", "url", "link", "thumbnailUrl"):
        val = str(item.get(key) or "").strip()
        if not val or not val.startswith(("http://", "https://")):
            continue
        if "drive.google.com/file/d/" in val:
            fid = _extract_drive_file_id(val) or file_id
            if fid:
                val = f"https://drive.google.com/uc?export=download&id={fid}"
        if val not in urls:
            urls.append(val)
    if file_id:
        for fallback in (
            f"https://drive.google.com/uc?export=download&id={file_id}",
            f"https://lh3.googleusercontent.com/d/{file_id}=w1400",
        ):
            if fallback not in urls:
                urls.append(fallback)
    return urls


def fetch_drive_photos(webhook_url: str) -> List[Dict[str, Any]]:
    """Fetch list of real photos from DRIVE_WEBHOOK_URL via HTTP GET."""
    if not webhook_url:
        print("[Drive] Chưa cấu hình DRIVE_WEBHOOK_URL — sẽ dùng nền gradient mặc định.")
        return []

    req = urllib.request.Request(
        webhook_url,
        headers={
            "Accept": "application/json, text/plain, */*",
            "User-Agent": "Mozilla/5.0 (compatible; QuangBinhBot/1.0)",
        },
        method="GET",
    )
    try:
        with urllib.request.urlopen(req, timeout=45) as resp:
            raw_text = resp.read().decode("utf-8", errors="replace").strip()
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace").strip().replace(webhook_url, "***")
        print(f"[Drive] Cảnh báo HTTP {exc.code} khi gọi DRIVE_WEBHOOK_URL: {body[:200]}", file=sys.stderr)
        return []
    except Exception as exc:
        print(
            f"[Drive] Cảnh báo lỗi kết nối DRIVE_WEBHOOK_URL: {str(exc).replace(webhook_url, '***')}",
            file=sys.stderr,
        )
        return []

    try:
        parsed = json.loads(raw_text)
    except json.JSONDecodeError:
        print("[Drive] Cảnh báo: DRIVE_WEBHOOK_URL không trả về JSON hợp lệ.", file=sys.stderr)
        return []

    raw_items: List[Any] = []
    if isinstance(parsed, list):
        raw_items = parsed
    elif isinstance(parsed, dict):
        for key in ("files", "images", "data", "items", "photos", "result"):
            val = parsed.get(key)
            if isinstance(val, list):
                raw_items = val
                break

    image_exts = (".jpg", ".jpeg", ".png", ".webp")
    photos: List[Dict[str, Any]] = []
    for entry in raw_items:
        if not isinstance(entry, dict):
            continue
        name = str(entry.get("name") or entry.get("filename") or entry.get("fileName") or entry.get("title") or "").strip()
        mime = str(entry.get("mimeType") or entry.get("mime_type") or entry.get("type") or "").lower()
        raw_url = str(entry.get("downloadUrl") or entry.get("download_url") or entry.get("directUrl") or entry.get("url") or entry.get("link") or "").strip()
        file_id = str(entry.get("id") or entry.get("fileId") or entry.get("file_id") or _extract_drive_file_id(raw_url)).strip()

        is_image = mime.startswith("image/") or name.lower().endswith(image_exts) or (not mime and file_id and not name.lower().endswith((".pdf", ".txt", ".doc", ".csv")))
        if not is_image:
            continue
        dl_urls = _build_drive_download_urls(entry, file_id)
        if not dl_urls:
            continue
        photos.append(
            {
                "id": file_id or name,
                "name": name or f"drive-photo-{len(photos) + 1}.jpg",
                "norm_name": _normalize_text_for_match(Path(name).stem if name else ""),
                "download_urls": dl_urls,
            }
        )

    print(f"[Drive] Đã lấy danh sách {len(photos)} ảnh thật từ DRIVE_WEBHOOK_URL.")
    return photos


def collect_recently_used_drive_photos(limit_posts: int = 8) -> Tuple[List[str], List[str]]:
    """Read recently used Drive photo names & IDs from recent caption.md files."""
    files: List[Path] = []
    for root in (POSTS_DIR, DRAFTS_DIR):
        if not root.is_dir():
            continue
        for child in root.iterdir():
            cap = child / "caption.md"
            if cap.is_file():
                files.append(cap)
    files.sort(key=lambda p: p.parent.name, reverse=True)

    recent_names: List[str] = []
    recent_ids: List[str] = []
    for cap in files[:limit_posts]:
        txt = cap.read_text(encoding="utf-8", errors="replace")
        for m in re.finditer(r"File ID:\s*`?([a-zA-Z0-9_-]{12,})`?", txt):
            fid = m.group(1).strip()
            if fid not in recent_ids:
                recent_ids.append(fid)
        for m in re.finditer(r"`([^`]+\.(?:jpg|jpeg|png|webp))`", txt, flags=re.IGNORECASE):
            nm = _normalize_text_for_match(Path(m.group(1)).stem)
            if nm and nm not in recent_names:
                recent_names.append(nm)
    return recent_names, recent_ids


def _score_photo_match(photo: Dict[str, Any], topic_phrases: List[str], topic_tokens: set) -> Tuple[int, List[str]]:
    """Score Drive filename relevance against topic phrases and tokens."""
    pnorm = photo.get("norm_name", "")
    if not pnorm:
        return 0, []

    matched: List[str] = []
    score = 0
    for phrase in topic_phrases:
        if len(phrase) >= 4 and phrase in pnorm:
            score += 4 if " " in phrase else 2
            if phrase not in matched:
                matched.append(phrase)

    ptokens = [t for t in pnorm.split() if len(t) >= 2 and t not in _VI_STOP_WORDS and not t.isdigit()]
    for tok in ptokens:
        if tok in topic_tokens and tok not in matched:
            score += 1
            matched.append(tok)
    return score, matched


def select_drive_photos_for_slides(
    photos: List[Dict[str, Any]],
    post_data: Dict[str, Any],
    slide_count: int,
) -> List[Tuple[Optional[Dict[str, Any]], str]]:
    """Pick best Drive photo for each slide (keyword match first, avoid recent & duplicate)."""
    if not photos:
        return [(None, "không có ảnh Drive") for _ in range(slide_count)]

    recent_names, recent_ids = collect_recently_used_drive_photos()

    # Build global topic keywords (title + slug + image_keywords + caption excerpt)
    base_text = " ".join(
        [
            str(post_data.get("title", "")),
            str(post_data.get("slug", "")),
            " ".join(str(k) for k in (post_data.get("image_keywords") or [])),
            str(post_data.get("caption", ""))[:400],
        ]
    )
    global_norm = _normalize_text_for_match(base_text)
    known_phrases = [
        "nhat le", "bao ninh", "phong nha", "thien duong", "suoi mooc", "nuoc mooc",
        "quang phu", "doi cat", "da nhay", "tam toa", "nha tho", "thanh co",
        "quang binh quan", "me suot", "bau tro", "dai giac", "bao tang",
        "quang truong", "khach san", "dac san", "mon an", "hai san", "chao canh",
        "banh loc", "dien gio", "dong hoi", "cau nhat le", "bai tam", "bien",
        "dong", "chua", "cafe", "an uong", "song",
    ]
    global_phrases = [p for p in known_phrases if p in global_norm]
    global_tokens = {
        t for t in global_norm.split() if len(t) >= 2 and t not in _VI_STOP_WORDS and not t.isdigit()
    }

    def is_recent(ph: Dict[str, Any]) -> bool:
        return (ph.get("id") in recent_ids) or (ph.get("norm_name") in recent_names)

    slides = post_data.get("slides", [])[:slide_count]
    used_ids: set = set()
    selections: List[Tuple[Optional[Dict[str, Any]], str]] = []

    for idx in range(slide_count):
        slide = slides[idx] if idx < len(slides) else {}
        slide_text = " ".join(
            [
                str(slide.get("heading", "")),
                str(slide.get("subtitle", "")),
                " ".join(str(x) for x in (slide.get("bullets") or [])),
                " ".join(str(x) for x in (slide.get("left_items") or [])),
            ]
        )
        snorm = _normalize_text_for_match(slide_text)
        sphrases = list(dict.fromkeys([p for p in known_phrases if p in snorm] + global_phrases))
        stokens = set(global_tokens) | {
            t for t in snorm.split() if len(t) >= 2 and t not in _VI_STOP_WORDS and not t.isdigit()
        }

        pool = [p for p in photos if p["id"] not in used_ids] or list(photos)
        scored = []
        for p in pool:
            sc, matched = _score_photo_match(p, sphrases, stokens)
            scored.append((sc, 0 if is_recent(p) else 1, random.random(), p, matched))

        keyword_hits = [x for x in scored if x[0] > 0]
        if keyword_hits:
            # Prefer highest keyword relevance, then not-recently-used, then random tie-break.
            keyword_hits.sort(key=lambda x: (x[0], x[1], x[2]), reverse=True)
            chosen_sc, chosen_fresh, _, chosen_photo, matched_terms = keyword_hits[0]
            freshness = "mới" if chosen_fresh else "dùng lại do khớp chủ đề"
            reason = f"khớp từ khóa {matched_terms[:3]} (điểm={chosen_sc}, {freshness})"
        else:
            fresh_pool = [p for p in pool if not is_recent(p)]
            pick_from = fresh_pool if fresh_pool else pool
            chosen_photo = random.choice(pick_from)
            reason = (
                "ngẫu nhiên từ ảnh chưa dùng gần đây"
                if fresh_pool
                else "ngẫu nhiên (tất cả ảnh Drive đều đã dùng gần đây)"
            )

        used_ids.add(chosen_photo["id"])
        selections.append((chosen_photo, reason))

    return selections


def download_drive_image(photo: Dict[str, Any]) -> Optional[Any]:
    """Download and decode a Google Drive image as RGBA PIL Image (EXIF-oriented)."""
    from PIL import Image, ImageOps

    for url in photo.get("download_urls", []):
        req = urllib.request.Request(
            url,
            headers={
                "User-Agent": "Mozilla/5.0 (compatible; QuangBinhBot/1.0)",
                "Accept": "image/*,*/*;q=0.8",
            },
            method="GET",
        )
        try:
            with urllib.request.urlopen(req, timeout=45) as resp:
                raw = resp.read()
            if len(raw) < 1024:
                continue
            img = Image.open(io.BytesIO(raw))
            img.load()
            img = ImageOps.exif_transpose(img).convert("RGBA")
            return img
        except Exception:
            continue
    return None


def render_slides(
    post_data: Dict[str, Any],
    out_dir: Path,
    pillar: str,
    date_label: str,
    drive_photos: Optional[List[Dict[str, Any]]] = None,
) -> Tuple[List[Path], str, List[Dict[str, str]]]:
    """Render 1-6 clean 1080x1350 carousel PNG slides with real Drive photo backgrounds."""
    from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps

    regular_path = _find_font_file("regular")
    semibold_path = _find_font_file("semibold") or regular_path
    bold_path = _find_font_file("bold") or semibold_path
    black_path = _find_font_file("black") or bold_path

    if not regular_path:
        raise RuntimeError(
            "Không tìm thấy font tiếng Việt (BeVietnamPro / Montserrat / SVN-Poppins / NotoSans / DejaVuSans). "
            "Hãy cài fonts-noto-core hoặc đặt font TTF vào scripts/fonts/."
        )

    used_font_label = Path(bold_path).stem if bold_path else Path(regular_path).stem

    def fnt(path: str, size: int) -> Any:
        return ImageFont.truetype(path, size)

    def wrap_text(draw: Any, text: str, font: Any, max_width: int) -> List[str]:
        words = text.split()
        if not words:
            return []
        lines: List[str] = []
        current = words[0]
        for w in words[1:]:
            trial = f"{current} {w}"
            bbox = draw.textbbox((0, 0), trial, font=font)
            if (bbox[2] - bbox[0]) <= max_width:
                current = trial
            else:
                lines.append(current)
                current = w
        lines.append(current)
        return lines

    def line_height(font: Any, mult: float = 1.32) -> int:
        bbox = font.getbbox("AgẮặƯư")
        return int((bbox[3] - bbox[1]) * mult)

    def draw_gradient(c1: Tuple[int, int, int], c2: Tuple[int, int, int]) -> Any:
        base = Image.new("RGBA", (SLIDE_W, SLIDE_H), (*c1, 255))
        draw = ImageDraw.Draw(base)
        for y in range(SLIDE_H):
            t = y / float(SLIDE_H - 1)
            r = int(c1[0] + (c2[0] - c1[0]) * t)
            g = int(c1[1] + (c2[1] - c1[1]) * t)
            b = int(c1[2] + (c2[2] - c1[2]) * t)
            draw.line([(0, y), (SLIDE_W, y)], fill=(r, g, b, 255))
        # Subtle decorative translucent circles evoking coastal waves
        overlay = Image.new("RGBA", (SLIDE_W, SLIDE_H), (0, 0, 0, 0))
        od = ImageDraw.Draw(overlay)
        od.ellipse((680, -220, 1320, 420), fill=(255, 255, 255, 22))
        od.ellipse((-240, 880, 480, 1600), fill=(255, 255, 255, 18))
        od.ellipse((540, 960, 1280, 1700), fill=(226, 179, 90, 26))
        return Image.alpha_composite(base, overlay)

    def load_logo_chip(size: int = 72) -> Optional[Any]:
        logo_path = PROJECT_ROOT / "Logo-du-lich-quang-binh.png"
        if not logo_path.is_file():
            return None
        logo = Image.open(logo_path).convert("RGBA")
        chip = Image.new("RGBA", (size, size), (0, 0, 0, 0))
        cd = ImageDraw.Draw(chip)
        cd.rounded_rectangle((0, 0, size - 1, size - 1), radius=16, fill=(255, 255, 255, 255))
        inner = int(size * 0.84)
        logo.thumbnail((inner, inner), Image.Resampling.LANCZOS)
        ox = (size - logo.width) // 2
        oy = (size - logo.height) // 2
        chip.alpha_composite(logo, (ox, oy))
        return chip

    def draw_shadow_card(canvas: Any, box: Tuple[int, int, int, int], radius: int = 28, fill: Tuple[int, int, int] = COLOR_WHITE, border: Optional[Tuple[int, int, int]] = None, border_w: int = 2) -> None:
        x1, y1, x2, y2 = box
        shadow = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
        sd = ImageDraw.Draw(shadow)
        sd.rounded_rectangle((x1, y1 + 8, x2, y2 + 8), radius=radius, fill=(16, 48, 66, 20))
        shadow = shadow.filter(ImageFilter.GaussianBlur(12))
        canvas.alpha_composite(shadow)
        d = ImageDraw.Draw(canvas)
        d.rounded_rectangle(box, radius=radius, fill=(*fill, 255), outline=(*border, 255) if border else None, width=border_w if border else 0)

    def draw_pill(d: Any, xy: Tuple[int, int], text: str, font: Any, bg: Tuple[int, int, int, int], fg: Tuple[int, int, int], pad_x: int = 22, pad_y: int = 10) -> int:
        x, y = xy
        bb = d.textbbox((0, 0), text, font=font)
        tw, th = bb[2] - bb[0], bb[3] - bb[1]
        pw, ph = tw + pad_x * 2, th + pad_y * 2
        d.rounded_rectangle((x, y, x + pw, y + ph), radius=ph // 2, fill=bg)
        d.text((x + pad_x - bb[0], y + pad_y - bb[1]), text, font=font, fill=fg)
        return pw

    def draw_header_light(canvas: Any, tag_text: str) -> None:
        d = ImageDraw.Draw(canvas)
        # Thin brand accent bar at top
        for x in range(SLIDE_W):
            t = x / float(SLIDE_W - 1)
            col = (
                int(COLOR_GREEN[0] + (COLOR_BLUE[0] - COLOR_GREEN[0]) * t),
                int(COLOR_GREEN[1] + (COLOR_BLUE[1] - COLOR_GREEN[1]) * t),
                int(COLOR_GREEN[2] + (COLOR_BLUE[2] - COLOR_GREEN[2]) * t),
                255,
            )
            d.line([(x, 0), (x, 10)], fill=col)

        logo = load_logo_chip(68)
        if logo:
            canvas.alpha_composite(logo, (64, 48))
        d.text((150, 54), "DU LỊCH QUẢNG BÌNH", font=fnt(bold_path, 25), fill=COLOR_GREEN)
        d.text((150, 86), "GÓC NHÌN NGƯỜI BẢN ĐỊA", font=fnt(semibold_path, 17), fill=COLOR_BLUE)

        pill_font = fnt(bold_path, 19)
        bb = d.textbbox((0, 0), tag_text, font=pill_font)
        pw = (bb[2] - bb[0]) + 44
        draw_pill(d, (SLIDE_W - 64 - pw, 58), tag_text, pill_font, (*COLOR_GREEN_SOFT, 255), COLOR_GREEN, pad_x=22, pad_y=12)

    def draw_footer_light(canvas: Any, idx: int, total: int) -> None:
        d = ImageDraw.Draw(canvas)
        d.line([(64, SLIDE_H - 96), (SLIDE_W - 64, SLIDE_H - 96)], fill=(215, 226, 222, 255), width=2)
        d.text((64, SLIDE_H - 68), "Khách hỏi, khách đáp. Nói không với quảng cáo, PR.", font=fnt(regular_path, 20), fill=COLOR_MUTED)

        # Progress dots + badge
        badge_txt = f"{idx}/{total}"
        bf = fnt(bold_path, 20)
        bb = d.textbbox((0, 0), badge_txt, font=bf)
        bw = (bb[2] - bb[0]) + 36
        bx = SLIDE_W - 64 - bw
        draw_pill(d, (bx, SLIDE_H - 76), badge_txt, bf, (*COLOR_BLUE, 255), COLOR_WHITE, pad_x=18, pad_y=9)

        dot_x = bx - 26
        for i in range(total, 0, -1):
            if i == idx:
                d.rounded_rectangle((dot_x - 28, SLIDE_H - 61, dot_x, SLIDE_H - 49), radius=6, fill=(*COLOR_GREEN, 255))
                dot_x -= 40
            else:
                d.ellipse((dot_x - 12, SLIDE_H - 61, dot_x, SLIDE_H - 49), fill=(204, 218, 213, 255))
                dot_x -= 24

    def draw_brand_footer_dark(canvas: Any, cta_text: str) -> None:
        d = ImageDraw.Draw(canvas)
        d.line([(64, SLIDE_H - 124), (SLIDE_W - 64, SLIDE_H - 124)], fill=(255, 255, 255, 65), width=2)
        logo = load_logo_chip(68)
        if logo:
            canvas.alpha_composite(logo, (64, SLIDE_H - 98))
        d.text((150, SLIDE_H - 93), "DU LỊCH QUẢNG BÌNH", font=fnt(bold_path, 24), fill=COLOR_WHITE)
        d.text((150, SLIDE_H - 60), "Khách hỏi, khách đáp. Nói không với quảng cáo, PR.", font=fnt(regular_path, 19), fill=(225, 240, 236))
        cf = fnt(bold_path, 21)
        bb = d.textbbox((0, 0), cta_text, font=cf)
        cw = (bb[2] - bb[0]) + 44
        draw_pill(d, (SLIDE_W - 64 - cw, SLIDE_H - 86), cta_text, cf, (*COLOR_WHITE, 255), COLOR_GREEN, pad_x=22, pad_y=12)

    def draw_photo_bg(
        raw_img: Any,
        *,
        top_alpha: int,
        mid_alpha: int,
        bottom_alpha: int,
        tint_rgb: Tuple[int, int, int] = (10, 30, 44),
        bottom_tint_rgb: Tuple[int, int, int] = (14, 52, 46),
    ) -> Any:
        """Crop/resize real Drive photo to 1080x1350 and apply smooth dark gradient overlay."""
        fitted = ImageOps.fit(
            raw_img,
            (SLIDE_W, SLIDE_H),
            method=Image.Resampling.LANCZOS,
            centering=(0.5, 0.45),
        ).convert("RGBA")
        overlay = Image.new("RGBA", (SLIDE_W, SLIDE_H), (0, 0, 0, 0))
        od = ImageDraw.Draw(overlay)
        for y in range(SLIDE_H):
            t = y / float(SLIDE_H - 1)
            if t < 0.45:
                u = t / 0.45
                alpha = int(top_alpha + (mid_alpha - top_alpha) * u)
                r, g, b = tint_rgb
            else:
                u = (t - 0.45) / 0.55
                alpha = int(mid_alpha + (bottom_alpha - mid_alpha) * u)
                r = int(tint_rgb[0] + (bottom_tint_rgb[0] - tint_rgb[0]) * u)
                g = int(tint_rgb[1] + (bottom_tint_rgb[1] - tint_rgb[1]) * u)
                b = int(tint_rgb[2] + (bottom_tint_rgb[2] - tint_rgb[2]) * u)
            od.line([(0, y), (SLIDE_W, y)], fill=(r, g, b, max(0, min(245, alpha))))
        return Image.alpha_composite(fitted, overlay)

    def draw_header_on_photo(canvas: Any, tag_text: str) -> None:
        d = ImageDraw.Draw(canvas)
        for x in range(SLIDE_W):
            t = x / float(SLIDE_W - 1)
            col = (
                int(COLOR_GREEN[0] + (COLOR_BLUE[0] - COLOR_GREEN[0]) * t),
                int(COLOR_GREEN[1] + (COLOR_BLUE[1] - COLOR_GREEN[1]) * t),
                int(COLOR_GREEN[2] + (COLOR_BLUE[2] - COLOR_GREEN[2]) * t),
                255,
            )
            d.line([(x, 0), (x, 8)], fill=col)

        logo = load_logo_chip(68)
        if logo:
            canvas.alpha_composite(logo, (64, 48))
        d.text((150, 54), "DU LỊCH QUẢNG BÌNH", font=fnt(bold_path, 25), fill=COLOR_WHITE)
        d.text((150, 86), "GÓC NHÌN NGƯỜI BẢN ĐỊA", font=fnt(semibold_path, 17), fill=(210, 236, 228))

        pill_font = fnt(bold_path, 19)
        bb = d.textbbox((0, 0), tag_text, font=pill_font)
        pw = (bb[2] - bb[0]) + 44
        draw_pill(d, (SLIDE_W - 64 - pw, 58), tag_text, pill_font, (255, 255, 255, 42), COLOR_WHITE, pad_x=22, pad_y=12)

    def draw_footer_on_photo(canvas: Any, idx: int, total: int, photo_credit: str = "") -> None:
        d = ImageDraw.Draw(canvas)
        if photo_credit:
            d.text((64, SLIDE_H - 132), f"Ảnh nền: {photo_credit}", font=fnt(regular_path, 18), fill=(215, 228, 225, 225))
        d.line([(64, SLIDE_H - 96), (SLIDE_W - 64, SLIDE_H - 96)], fill=(255, 255, 255, 70), width=2)
        d.text((64, SLIDE_H - 68), "Khách hỏi, khách đáp. Nói không với quảng cáo, PR.", font=fnt(regular_path, 20), fill=(232, 243, 240))

        badge_txt = f"{idx}/{total}"
        bf = fnt(bold_path, 20)
        bb = d.textbbox((0, 0), badge_txt, font=bf)
        bw = (bb[2] - bb[0]) + 36
        bx = SLIDE_W - 64 - bw
        draw_pill(d, (bx, SLIDE_H - 76), badge_txt, bf, (*COLOR_WHITE, 255), COLOR_GREEN, pad_x=18, pad_y=9)

        dot_x = bx - 26
        for j in range(total, 0, -1):
            if j == idx:
                d.rounded_rectangle((dot_x - 28, SLIDE_H - 61, dot_x, SLIDE_H - 49), radius=6, fill=(*COLOR_GOLD, 255))
                dot_x -= 40
            else:
                d.ellipse((dot_x - 12, SLIDE_H - 61, dot_x, SLIDE_H - 49), fill=(255, 255, 255, 110))
                dot_x -= 24

    def draw_glass_panel(canvas: Any, box: Tuple[int, int, int, int], radius: int = 26, fill_rgba: Tuple[int, int, int, int] = (10, 28, 40, 152), border_rgba: Tuple[int, int, int, int] = (255, 255, 255, 65), border_w: int = 2) -> None:
        overlay = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
        od = ImageDraw.Draw(overlay)
        od.rounded_rectangle(box, radius=radius, fill=fill_rgba, outline=border_rgba, width=border_w)
        canvas.alpha_composite(overlay)

    def clean_photo_label(filename: str) -> str:
        stem = Path(filename).stem
        stem = re.sub(r"\s+\d+$", "", stem).strip()
        return stem or filename

    slides = post_data["slides"][:6]
    total = len(slides)
    out_paths: List[Path] = []
    used_drive_records: List[Dict[str, str]] = []
    pillar_badge = PILLARS[pillar]["badge"]

    drive_pool = list(drive_photos or [])
    planned_photos = select_drive_photos_for_slides(drive_pool, post_data, total)
    downloaded_cache: Dict[str, Optional[Any]] = {}

    def resolve_slide_photo(slide_idx: int) -> Tuple[Optional[Any], Optional[Dict[str, str]]]:
        chosen_meta, reason = planned_photos[slide_idx - 1]
        if not chosen_meta:
            print(f"[Drive] Slide {slide_idx:02d}: dùng nền mặc định ({reason}).")
            return None, None

        candidates_to_try = [chosen_meta]
        # Add up to 2 backup photos in case the selected URL fails to download.
        for backup in drive_pool:
            if backup["id"] != chosen_meta["id"] and len(candidates_to_try) < 3:
                candidates_to_try.append(backup)

        for attempt_idx, meta_item in enumerate(candidates_to_try):
            fid = meta_item["id"]
            if fid not in downloaded_cache:
                downloaded_cache[fid] = download_drive_image(meta_item)
            img_obj = downloaded_cache[fid]
            if img_obj is not None:
                final_reason = reason if attempt_idx == 0 else f"dự phòng vì ảnh trước lỗi tải"
                print(
                    f"[Drive] Slide {slide_idx:02d} -> {meta_item['name']} "
                    f"(id={fid}, {final_reason})"
                )
                return img_obj, {
                    "slide": f"slide-{slide_idx:02d}.png",
                    "name": meta_item["name"],
                    "id": fid,
                    "reason": final_reason,
                }
            print(
                f"[Drive] Slide {slide_idx:02d}: không tải được '{meta_item['name']}' (id={fid}), thử ảnh khác...",
                file=sys.stderr,
            )

        print(
            f"[Drive] Slide {slide_idx:02d}: lỗi tải ảnh Drive — fallback về nền gradient mặc định.",
            file=sys.stderr,
        )
        return None, None

    for i, slide in enumerate(slides, start=1):
        stype = str(slide.get("type", "point")).lower()
        tag = str(slide.get("tag") or pillar_badge).upper()
        heading = str(slide.get("heading") or post_data["title"]).strip()
        subtitle = str(slide.get("subtitle") or "").strip()
        bullets = [str(b).strip() for b in (slide.get("bullets") or []) if str(b).strip()]
        note = str(slide.get("note") or "").strip()

        raw_bg, bg_record = resolve_slide_photo(i)
        if bg_record:
            used_drive_records.append(bg_record)
        credit_txt = clean_photo_label(bg_record["name"]) if bg_record else ""

        if stype == "cover" or (i == 1 and stype != "closing"):
            if raw_bg is not None:
                canvas = draw_photo_bg(raw_bg, top_alpha=125, mid_alpha=72, bottom_alpha=220)
            else:
                canvas = draw_gradient(COLOR_BLUE, COLOR_GREEN)
            d = ImageDraw.Draw(canvas)
            draw_pill(d, (64, 64), f"• {pillar_badge}", fnt(bold_path, 21), (10, 28, 40, 120), COLOR_WHITE, pad_x=24, pad_y=12)
            df = fnt(semibold_path, 20)
            dbb = d.textbbox((0, 0), date_label, font=df)
            dw = (dbb[2] - dbb[0]) + 44
            draw_pill(d, (SLIDE_W - 64 - dw, 64), date_label, df, (10, 28, 40, 120), COLOR_WHITE, pad_x=22, pad_y=12)

            # Push cover text slightly lower when over a real photo so scenery shines above
            title_font = fnt(black_path, 72)
            tlines = wrap_text(d, heading.upper(), title_font, SLIDE_W - 140)[:4]
            sub_font = fnt(regular_path, 31)
            slines = wrap_text(d, subtitle, sub_font, SLIDE_W - 160)[:3] if subtitle else []

            lh_t = line_height(title_font, 1.24)
            lh_s = line_height(sub_font, 1.38)
            block_h = len(tlines) * lh_t + 34 + (len(slines) * lh_s if slines else 0)
            if raw_bg is not None:
                y = max(560, SLIDE_H - 220 - block_h)
            else:
                y = max(300, (SLIDE_H - 180 - block_h) // 2 + 40)

            d.rounded_rectangle((64, y - 30, 152, y - 20), radius=5, fill=(*COLOR_GOLD, 255))
            for ln_idx, ln in enumerate(tlines):
                color = (165, 240, 202) if ln_idx == 1 else COLOR_WHITE
                d.text((64, y), ln, font=title_font, fill=color)
                y += lh_t

            if slines:
                y += 24
                for sln in slines:
                    d.text((64, y), sln, font=sub_font, fill=(236, 246, 243))
                    y += lh_s

            if credit_txt:
                d.text((64, SLIDE_H - 156), f"Ảnh nền: {credit_txt}", font=fnt(regular_path, 18), fill=(215, 228, 225, 225))
            draw_brand_footer_dark(canvas, f"Lướt xem ->  1/{total}")

        elif stype == "closing" or i == total:
            if raw_bg is not None:
                canvas = draw_photo_bg(raw_bg, top_alpha=155, mid_alpha=145, bottom_alpha=225)
            else:
                canvas = draw_gradient(COLOR_BLUE, (22, 92, 74))
            d = ImageDraw.Draw(canvas)
            draw_pill(d, (64, 64), f"• {tag}", fnt(bold_path, 21), (10, 28, 40, 125), COLOR_WHITE, pad_x=24, pad_y=12)
            draw_pill(d, (SLIDE_W - 160, 64), f"{i}/{total}", fnt(bold_path, 21), (10, 28, 40, 125), COLOR_WHITE, pad_x=24, pad_y=12)

            d.text((64, 185), "KHÁCH HỎI, KHÁCH ĐÁP", font=fnt(bold_path, 24), fill=COLOR_GOLD)
            hf = fnt(black_path, 54)
            hlines = wrap_text(d, heading, hf, SLIDE_W - 128)[:3]
            y = 232
            for ln in hlines:
                d.text((64, y), ln, font=hf, fill=COLOR_WHITE)
                y += line_height(hf, 1.24)

            options = slide.get("options") or [
                {"key": "A", "label": "Phương án 1", "desc": "Phù hợp đi gọn nhẹ"},
                {"key": "B", "label": "Phương án 2", "desc": "Thích trải nghiệm kỹ"},
                {"key": "C", "label": "Có gợi ý khác", "desc": "Bình luận chia sẻ thêm"},
            ]
            y = max(y + 44, 460)
            opt_colors = [COLOR_GREEN, COLOR_BLUE, COLOR_CORAL]
            for oi, opt in enumerate(options[:3]):
                key_lbl = str(opt.get("key", chr(65 + oi)))[:2]
                olabel = str(opt.get("label", "")).strip()
                odesc = str(opt.get("desc", "")).strip()
                card_h = 148
                if raw_bg is not None:
                    draw_glass_panel(canvas, (64, y, SLIDE_W - 64, y + card_h), radius=26, fill_rgba=(255, 255, 255, 236), border_rgba=(255, 255, 255, 255), border_w=2)
                else:
                    draw_shadow_card(canvas, (64, y, SLIDE_W - 64, y + card_h), radius=26, fill=COLOR_WHITE)
                d = ImageDraw.Draw(canvas)
                badge_col = opt_colors[oi % len(opt_colors)]
                d.rounded_rectangle((96, y + 34, 176, y + 114), radius=20, fill=(*badge_col, 255))
                kf = fnt(black_path, 38)
                kb = d.textbbox((0, 0), key_lbl, font=kf)
                d.text((136 - (kb[2] - kb[0]) // 2 - kb[0], y + 74 - (kb[3] - kb[1]) // 2 - kb[1]), key_lbl, font=kf, fill=COLOR_WHITE)
                d.text((206, y + 34), olabel, font=fnt(bold_path, 30), fill=COLOR_DARK)
                if odesc:
                    d.text((206, y + 80), odesc, font=fnt(regular_path, 23), fill=COLOR_MUTED)
                y += card_h + 28

            if note:
                ny = min(y + 20, SLIDE_H - 250)
                nf = fnt(semibold_path, 24)
                nlines = wrap_text(d, note, nf, SLIDE_W - 190)[:2]
                nh = max(84, len(nlines) * line_height(nf, 1.3) + 34)
                draw_glass_panel(canvas, (64, ny, SLIDE_W - 64, ny + nh), radius=22, fill_rgba=(10, 28, 40, 140), border_rgba=(255, 255, 255, 85), border_w=2)
                d = ImageDraw.Draw(canvas)
                ty = ny + (nh - len(nlines) * line_height(nf, 1.3)) // 2 + 2
                for nln in nlines:
                    d.text((96, ty), nln, font=nf, fill=COLOR_WHITE)
                    ty += line_height(nf, 1.3)

            if credit_txt:
                d.text((64, SLIDE_H - 156), f"Ảnh nền: {credit_txt}", font=fnt(regular_path, 18), fill=(215, 228, 225, 225))
            draw_brand_footer_dark(canvas, "Lưu bài khi cần")

        elif stype == "compare":
            on_photo = raw_bg is not None
            if on_photo:
                canvas = draw_photo_bg(raw_bg, top_alpha=155, mid_alpha=125, bottom_alpha=225)
                draw_header_on_photo(canvas, f"PHẦN {i - 1} • {tag}")
            else:
                canvas = Image.new("RGBA", (SLIDE_W, SLIDE_H), (*COLOR_BG_LIGHT, 255))
                draw_header_light(canvas, f"PHẦN {i - 1} • {tag}")
            d = ImageDraw.Draw(canvas)

            hf = fnt(black_path, 52)
            hlines = wrap_text(d, heading, hf, SLIDE_W - 128)[:2]
            y = 178
            for ln in hlines:
                d.text((64, y), ln, font=hf, fill=COLOR_WHITE if on_photo else COLOR_DARK)
                y += line_height(hf, 1.24)
            y += 38

            left_title = str(slide.get("left_title") or "NÊN CHỌN").upper()
            right_title = str(slide.get("right_title") or "NÊN BỎ / TRÁNH").upper()
            left_items = [str(x).strip() for x in (slide.get("left_items") or bullets[:2]) if str(x).strip()][:4]
            right_items = [str(x).strip() for x in (slide.get("right_items") or bullets[2:]) if str(x).strip()][:4]

            def draw_compare_block(title_txt: str, items: List[str], accent: Tuple[int, int, int], soft_bg: Tuple[int, int, int], top_y: int) -> int:
                bf = fnt(regular_path, 28)
                lh = line_height(bf, 1.35)
                est_h = 112
                wrapped_items = [wrap_text(d, it, bf, SLIDE_W - 220)[:3] for it in items]
                for wl in wrapped_items:
                    est_h += max(1, len(wl)) * lh + 26
                est_h = max(est_h, 240)
                if on_photo:
                    glass_fill = (10, 32, 30, 162) if accent == COLOR_GREEN else (58, 18, 22, 168)
                    draw_glass_panel(canvas, (64, top_y, SLIDE_W - 64, top_y + est_h), radius=28, fill_rgba=glass_fill, border_rgba=(*accent, 220), border_w=3)
                else:
                    draw_shadow_card(canvas, (64, top_y, SLIDE_W - 64, top_y + est_h), radius=28, fill=soft_bg, border=accent, border_w=2)
                cd = ImageDraw.Draw(canvas)
                draw_pill(cd, (96, top_y + 28), title_txt, fnt(bold_path, 22), (*accent, 255), COLOR_WHITE, pad_x=22, pad_y=10)
                cy = top_y + 98
                txt_col = COLOR_WHITE if on_photo else COLOR_DARK
                for wl in wrapped_items:
                    cd.ellipse((100, cy + 12, 118, cy + 30), fill=(*accent, 255))
                    for ltxt in wl:
                        cd.text((138, cy), ltxt, font=bf, fill=txt_col)
                        cy += lh
                    cy += 22
                return top_y + est_h

            y = draw_compare_block(left_title, left_items, COLOR_GREEN, COLOR_WHITE, y)
            y += 32
            if right_items:
                y = draw_compare_block(right_title, right_items, COLOR_CORAL, COLOR_CORAL_SOFT, y)

            if note and y + 110 < SLIDE_H - 140:
                ny = min(y + 30, SLIDE_H - 235)
                nf = fnt(semibold_path, 23)
                nlines = wrap_text(d, note, nf, SLIDE_W - 190)[:2]
                nh = len(nlines) * line_height(nf, 1.3) + 40
                if on_photo:
                    draw_glass_panel(canvas, (64, ny, SLIDE_W - 64, ny + nh), radius=20, fill_rgba=(14, 42, 62, 175), border_rgba=(*COLOR_GOLD, 210), border_w=2)
                    d = ImageDraw.Draw(canvas)
                    ty = ny + 20
                    for nln in nlines:
                        d.text((98, ty), nln, font=nf, fill=COLOR_WHITE)
                        ty += line_height(nf, 1.3)
                else:
                    d.rounded_rectangle((64, ny, SLIDE_W - 64, ny + nh), radius=20, fill=(*COLOR_BLUE_SOFT, 255))
                    d.rounded_rectangle((64, ny, 76, ny + nh), radius=6, fill=(*COLOR_BLUE, 255))
                    ty = ny + 20
                    for nln in nlines:
                        d.text((98, ty), nln, font=nf, fill=COLOR_DARK)
                        ty += line_height(nf, 1.3)

            if on_photo:
                draw_footer_on_photo(canvas, i, total, credit_txt)
            else:
                draw_footer_light(canvas, i, total)

        else:
            on_photo = raw_bg is not None
            if on_photo:
                canvas = draw_photo_bg(raw_bg, top_alpha=155, mid_alpha=125, bottom_alpha=225)
                draw_header_on_photo(canvas, f"PHẦN {i - 1} • {tag}")
            else:
                canvas = Image.new("RGBA", (SLIDE_W, SLIDE_H), (*COLOR_BG_LIGHT, 255))
                draw_header_light(canvas, f"PHẦN {i - 1} • {tag}")
            d = ImageDraw.Draw(canvas)

            hf = fnt(black_path, 54)
            hlines = wrap_text(d, heading, hf, SLIDE_W - 128)[:3]
            y = 178
            for ln in hlines:
                d.text((64, y), ln, font=hf, fill=COLOR_WHITE if on_photo else COLOR_DARK)
                y += line_height(hf, 1.24)

            if subtitle:
                y += 10
                sf = fnt(regular_path, 27)
                for sln in wrap_text(d, subtitle, sf, SLIDE_W - 128)[:2]:
                    d.text((64, y), sln, font=sf, fill=(224, 238, 235) if on_photo else COLOR_MUTED)
                    y += line_height(sf, 1.32)

            y += 40
            card_colors = [COLOR_GREEN, COLOR_BLUE]
            for bi, bullet in enumerate(bullets[:4]):
                bf = fnt(semibold_path, 30)
                blines = wrap_text(d, bullet, bf, SLIDE_W - 260)[:3]
                bh = max(118, len(blines) * line_height(bf, 1.34) + 52)
                if y + bh > SLIDE_H - 225:
                    break
                accent = card_colors[bi % 2]
                if on_photo:
                    draw_glass_panel(canvas, (64, y, SLIDE_W - 64, y + bh), radius=26, fill_rgba=(10, 28, 40, 158), border_rgba=(*accent, 210), border_w=2)
                else:
                    draw_shadow_card(canvas, (64, y, SLIDE_W - 64, y + bh), radius=26, fill=COLOR_WHITE)
                cd = ImageDraw.Draw(canvas)
                cd.rounded_rectangle((96, y + (bh - 58) // 2, 154, y + (bh + 58) // 2), radius=16, fill=(*accent, 255))
                num_txt = f"0{bi + 1}"
                nf_num = fnt(bold_path, 26)
                nb = cd.textbbox((0, 0), num_txt, font=nf_num)
                cd.text((125 - (nb[2] - nb[0]) // 2 - nb[0], y + bh // 2 - (nb[3] - nb[1]) // 2 - nb[1]), num_txt, font=nf_num, fill=COLOR_WHITE)

                ty = y + (bh - len(blines) * line_height(bf, 1.34)) // 2
                txt_col = COLOR_WHITE if on_photo else COLOR_DARK
                for bln in blines:
                    cd.text((184, ty), bln, font=bf, fill=txt_col)
                    ty += line_height(bf, 1.34)
                y += bh + 26

            if note and y + 90 < SLIDE_H - 135:
                ny = min(y + 18, SLIDE_H - 235)
                nf = fnt(semibold_path, 23)
                nlines = wrap_text(d, note, nf, SLIDE_W - 190)[:2]
                nh = len(nlines) * line_height(nf, 1.32) + 40
                if on_photo:
                    draw_glass_panel(canvas, (64, ny, SLIDE_W - 64, ny + nh), radius=20, fill_rgba=(14, 42, 62, 175), border_rgba=(*COLOR_GOLD, 210), border_w=2)
                    d = ImageDraw.Draw(canvas)
                    ty = ny + 20
                    for nln in nlines:
                        d.text((98, ty), nln, font=nf, fill=COLOR_WHITE)
                        ty += line_height(nf, 1.32)
                else:
                    d.rounded_rectangle((64, ny, SLIDE_W - 64, ny + nh), radius=20, fill=(*COLOR_GOLD_SOFT, 255))
                    d.rounded_rectangle((64, ny, 76, ny + nh), radius=6, fill=(*COLOR_GOLD, 255))
                    ty = ny + 20
                    for nln in nlines:
                        d.text((98, ty), nln, font=nf, fill=COLOR_DARK)
                        ty += line_height(nf, 1.32)

            if on_photo:
                draw_footer_on_photo(canvas, i, total, credit_txt)
            else:
                draw_footer_light(canvas, i, total)

        out_file = out_dir / f"slide-{i:02d}.png"
        canvas.convert("RGB").save(out_file, format="PNG", optimize=True)
        out_paths.append(out_file)

    return out_paths, used_font_label, used_drive_records


def write_caption_md(
    out_dir: Path,
    post_data: Dict[str, Any],
    pillar: str,
    date_str: str,
    slide_count: int,
    font_label: str,
    model: str,
    is_sensitive: bool,
    used_drive_records: Optional[List[Dict[str, str]]] = None,
) -> Path:
    meta = PILLARS[pillar]
    status_label = (
        "[CẦN DUYỆT ĐẶC BIỆT - NHẠY CẢM]"
        if is_sensitive
        else "Chờ duyệt (sinh tự động bằng Gemini API)"
    )
    verify_notes = post_data.get("verify_notes") or [
        "Kiểm tra lại thông tin thực tế, thời tiết và tình trạng điểm đến trước khi đăng."
    ]
    verify_md = "\n".join(f"  - {item}" for item in verify_notes)
    safety_line = (
        f"\n- **Cảnh báo an toàn:** {post_data.get('safety_reason') or 'Có nội dung nhạy cảm, cần chủ kênh tự duyệt kỹ.'}"
        if is_sensitive
        else ""
    )
    if used_drive_records:
        drive_lines = "\n".join(
            f"  - {r['slide']}: `{r['name']}` (File ID: `{r['id']}`, {r['reason']})"
            for r in used_drive_records
        )
        visual_note = f"ảnh thật từ Google Drive + lớp gradient tối + chữ `{font_label}`"
        drive_block = f"\n- **Ảnh Drive đã sử dụng:**\n{drive_lines}"
    else:
        visual_note = f"nền gradient thương hiệu mặc định (`#248758`, `#1F648B`, `#FFFFFF`)"
        drive_block = "\n- **Ảnh Drive đã sử dụng:** *(không có — dùng nền mặc định)*"

    content = f"""# GÓI BÀI ĐĂNG — {post_data['title'].strip()} ({date_str})

## Thông tin nội bộ (KHÔNG đăng phần này lên Fanpage)

- **Mã tuyến:** `{pillar}` — {meta['name']} ({int(meta['weight'] * 100)}% tỷ trọng)
- **Trạng thái:** `{status_label}`{safety_line}
- **Nguồn tạo:** Script `scripts/generate_daily_post.py` (`{model}`)
- **Bộ ảnh lướt:** {slide_count} trang (`slide-01.png` ... `slide-{slide_count:02d}.png`), kích thước `1080×1350px` (4:5), {visual_note}.
- **Font chữ đã dùng trên slide:** `{font_label}`{drive_block}
- **Điểm chủ kênh cần tự kiểm lại trước khi đăng:**
{verify_md}

---

## Tiêu đề (Title)

{post_data['title'].strip()}

---

## Caption đăng Fanpage

{post_data['caption'].strip()}
"""
    path = out_dir / "caption.md"
    path.write_text(content, encoding="utf-8")
    return path


def allocate_post_dir(base_dir: Path, date_prefix: str, slug: str) -> Path:
    """Create a unique YYYY-MM-DD-<slug> folder without overwriting older posts."""
    base_dir.mkdir(parents=True, exist_ok=True)
    candidate = base_dir / f"{date_prefix}-{slug}"
    counter = 2
    while candidate.exists():
        candidate = base_dir / f"{date_prefix}-{slug}-{counter}"
        counter += 1
    candidate.mkdir(parents=True, exist_ok=False)
    return candidate


def main() -> int:
    parser = argparse.ArgumentParser(description="Tự động tạo 1 bài mới hàng ngày bằng Gemini API.")
    parser.add_argument("--pillar", choices=list(PILLARS.keys()), help="Ép chọn mã tuyến (Q&A, RV, KN, TT).")
    parser.add_argument("--date", help="Ngày đặt tên thư mục YYYY-MM-DD (mặc định: hôm nay giờ VN).")
    parser.add_argument("--dry-run", action="store_true", help="Chỉ kiểm tra chọn tuyến & prompt, không gọi Gemini hay tạo thư mục.")
    parser.add_argument(
        "--write-path",
        help="Ghi đường dẫn tương đối của thư mục bài vừa tạo vào file này (tiện cho GitHub Actions).",
    )
    args = parser.parse_args()

    load_env_file()
    now_vn = datetime.now(VN_TZ)
    date_prefix = args.date or now_vn.strftime("%Y-%m-%d")
    date_label = now_vn.strftime("%d/%m/%Y")

    existing = collect_existing_posts()
    pillar = choose_pillar(existing, forced=args.pillar)
    model = os.environ.get("GEMINI_MODEL", DEFAULT_GEMINI_MODEL).strip() or DEFAULT_GEMINI_MODEL

    print(f"Ngày chạy (VN): {date_prefix} | Số bài đã có: {len(existing)}")
    print(f"Tuyến được chọn: {pillar} ({PILLARS[pillar]['name']})")
    print(f"Model Gemini: {model}")

    if args.dry_run:
        print("\nCác bài cũ đang được loại trừ trùng lặp:")
        for r in existing:
            print(f"  - {r['folder']} | {r['pillar'] or '?'} | {r['title']}")
        print("\nDRY RUN hoàn tất (không gọi Gemini API, không tạo thư mục mới).")
        return 0

    env = require_env("GEMINI_API_KEY")
    prompt = build_prompt(now_vn, pillar, existing)
    post_data, used_model = call_gemini_json(env["GEMINI_API_KEY"], model, prompt)

    is_sensitive = bool(post_data.get("safety_flag"))
    target_root = DRAFTS_DIR if is_sensitive else POSTS_DIR
    slug = slugify_vi(str(post_data.get("slug") or post_data["title"]))
    out_dir = allocate_post_dir(target_root, date_prefix, slug)

    drive_webhook_url = os.environ.get("DRIVE_WEBHOOK_URL", "").strip()
    drive_photos = fetch_drive_photos(drive_webhook_url)

    slides, font_label, used_drive_records = render_slides(
        post_data, out_dir, pillar, date_label, drive_photos=drive_photos
    )
    caption_path = write_caption_md(
        out_dir,
        post_data,
        pillar,
        date_prefix,
        len(slides),
        font_label,
        used_model,
        is_sensitive,
        used_drive_records=used_drive_records,
    )

    rel_dir = str(out_dir.relative_to(PROJECT_ROOT))
    print(f"Đã tạo bài mới: {rel_dir}")
    print(f"Caption: {caption_path.relative_to(PROJECT_ROOT)}")
    print(f"Slides ({len(slides)} trang): {[p.name for p in slides]}")
    if is_sensitive:
        print("CẢNH BÁO: Bài có safety_flag=true nên đã lưu vào ban-nhap/ (không tự gửi duyệt đăng).")

    if args.write_path:
        Path(args.write_path).write_text(rel_dir + "\n", encoding="utf-8")

    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"LỖI: {exc}", file=sys.stderr)
        raise SystemExit(1)
