#!/usr/bin/env python3
"""Send the latest draft (slide-*.png album + caption.md) to Telegram for approval.

Saves pending post metadata into pending_post.json for publish_to_facebook.py.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Tuple

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from common import (
    PENDING_STATE_FILE,
    PROJECT_ROOT,
    extract_publishable_caption,
    get_latest_telegram_update_id,
    load_env_file,
    load_pending_state,
    require_env,
    resolve_post_dir,
    save_pending_state,
    sort_slides,
    split_telegram_text,
    telegram_api_call,
)


def send_album(token: str, chat_id: str, slides: List[Path], album_label: str) -> List[int]:
    """Send slide-*.png files to Telegram via sendMediaGroup (chunks of max 10)."""
    message_ids: List[int] = []
    for chunk_start in range(0, len(slides), 10):
        chunk = slides[chunk_start : chunk_start + 10]
        media_items = []
        files: List[Tuple[str, Path]] = []
        for idx, slide_path in enumerate(chunk):
            attach_name = f"photo_{idx}"
            item = {"type": "photo", "media": f"attach://{attach_name}"}
            if chunk_start == 0 and idx == 0 and album_label:
                item["caption"] = album_label[:1000]
            media_items.append(item)
            files.append((attach_name, slide_path))

        fields = [
            ("chat_id", str(chat_id)),
            ("media", json.dumps(media_items, ensure_ascii=False)),
        ]
        res = telegram_api_call(token, "sendMediaGroup", fields=fields, files=files, timeout=120)
        for msg in res.get("result", []):
            if "message_id" in msg:
                message_ids.append(int(msg["message_id"]))
    return message_ids


def send_caption_messages(token: str, chat_id: str, caption: str, post_rel: str, slide_count: int) -> int:
    """Send full publishable caption + approval instructions via sendMessage."""
    chunks = split_telegram_text(caption, max_len=3800)
    last_message_id = 0
    for chunk in chunks:
        res = telegram_api_call(
            token,
            "sendMessage",
            payload={
                "chat_id": str(chat_id),
                "text": chunk,
                "disable_web_page_preview": True,
            },
        )
        last_message_id = int(res.get("result", {}).get("message_id", 0))

    footer = (
        f"Thư mục chờ duyệt: {post_rel}\n"
        f"Số ảnh lướt: {slide_count} trang\n\n"
        "Trả lời /duyet hoặc ok để tự đăng Album lên Fanpage Du lịch Quảng Bình."
    )
    res_footer = telegram_api_call(
        token,
        "sendMessage",
        payload={
            "chat_id": str(chat_id),
            "text": footer,
            "disable_web_page_preview": True,
        },
    )
    return int(res_footer.get("result", {}).get("message_id", last_message_id))


def main() -> int:
    parser = argparse.ArgumentParser(description="Gửi bài nháp mới nhất về Telegram để duyệt.")
    parser.add_argument(
        "--post-dir",
        help="Đường dẫn thư mục bài đăng (mặc định: lấy thư mục mới nhất trong bai-dang/).",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Chỉ kiểm tra ảnh, caption và in thông tin — không gửi Telegram, không ghi pending_post.json.",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Bỏ qua kiểm tra trùng với bài đang chờ duyệt trong pending_post.json.",
    )
    args = parser.parse_args()

    load_env_file()
    post_dir = resolve_post_dir(args.post_dir)
    slides = sort_slides(post_dir)
    caption_path = post_dir / "caption.md"
    caption = extract_publishable_caption(caption_path)
    post_rel = str(post_dir.relative_to(PROJECT_ROOT))

    existing_state = load_pending_state()
    if (
        not args.force
        and existing_state.get("status") == "pending"
        and existing_state.get("post_dir") == post_rel
    ):
        print(f"Bài {post_rel} đã được gửi chờ duyệt trước đó. Dùng --force nếu muốn gửi lại.")
        return 0

    print(f"Thư mục bài: {post_rel}")
    print(f"Thứ tự ảnh ({len(slides)} trang): {[p.name for p in slides]}")
    print(f"Độ dài caption sẽ đăng: {len(caption)} ký tự")

    if args.dry_run:
        print("\n--- XEM TRƯỚC CAPTION (DRY RUN) ---")
        print(caption)
        print("--- HẾT DRY RUN (không gửi Telegram, không cập nhật pending_post.json) ---")
        return 0

    env = require_env("TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID")
    token = env["TELEGRAM_BOT_TOKEN"]
    chat_id = env["TELEGRAM_CHAT_ID"]

    # Record current Telegram update offset BEFORE sending so stale /duyet commands never auto-publish.
    prev_update_id = max(
        int(existing_state.get("last_processed_update_id", 0)),
        get_latest_telegram_update_id(token),
    )
    sent_epoch = int(time.time())
    sent_at = datetime.now(timezone.utc).isoformat()

    album_label = f"BÀI MỚI CHỜ DUYỆT: {post_dir.name} ({len(slides)} ảnh)"
    media_message_ids = send_album(token, chat_id, slides, album_label)
    caption_message_id = send_caption_messages(token, chat_id, caption, post_rel, len(slides))

    new_state = {
        "status": "pending",
        "post_dir": post_rel,
        "caption_file": "caption.md",
        "slides": [p.name for p in slides],
        "sent_at": sent_at,
        "sent_at_epoch": sent_epoch,
        "min_update_id": prev_update_id,
        "last_processed_update_id": prev_update_id,
        "telegram_media_message_ids": media_message_ids,
        "telegram_caption_message_id": caption_message_id,
        "last_published": existing_state.get("last_published"),
    }
    save_pending_state(new_state, PENDING_STATE_FILE)

    print(f"Đã gửi thành công {len(slides)} ảnh + caption về Telegram.")
    print(f"Đã lưu trạng thái chờ duyệt vào {PENDING_STATE_FILE.relative_to(PROJECT_ROOT)}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"LỖI: {exc}", file=sys.stderr)
        raise SystemExit(1)
