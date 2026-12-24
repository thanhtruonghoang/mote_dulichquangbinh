#!/usr/bin/env python3
"""Check Telegram for /duyet or ok approval and publish the pending album to Facebook.

Workflow:
1. Read pending_post.json. Exit cleanly if no draft is waiting.
2. Call Telegram getUpdates and check messages from TELEGRAM_CHAT_ID sent AFTER the draft.
3. Only when the latest command is /duyet (or ok):
   - Upload each slide-*.png via /{FB_PAGE_ID}/photos (published=false) to get media_fbid.
   - Publish 1 single Album post via /{FB_PAGE_ID}/feed with message + attached_media.
   - Confirm success on Telegram (with post permalink if available).
   - Clear pending status in pending_post.json so the post is never published twice.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import urllib.parse
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from common import (
    DEFAULT_FB_GRAPH_VERSION,
    PENDING_STATE_FILE,
    PROJECT_ROOT,
    extract_publishable_caption,
    http_json,
    load_env_file,
    load_pending_state,
    require_env,
    resolve_post_dir,
    save_pending_state,
    sort_slides,
    telegram_api_call,
)

APPROVE_PATTERN = re.compile(r"^(/duyet(@\w+)?|ok)$", re.IGNORECASE)


def find_approval_command(
    token: str,
    chat_id: str,
    min_update_id: int,
    sent_at_epoch: int,
) -> Tuple[Optional[str], int]:
    """Return (matched_command, max_update_id) for messages strictly after draft dispatch."""
    payload: Dict[str, Any] = {"limit": 100, "timeout": 0}
    if min_update_id > 0:
        payload["offset"] = min_update_id + 1

    res = telegram_api_call(token, "getUpdates", payload=payload)
    updates = res.get("result", [])

    max_update_id = min_update_id
    latest_match: Optional[str] = None
    expected_chat = str(chat_id).strip()

    for update in updates:
        uid = int(update.get("update_id", 0))
        if uid > max_update_id:
            max_update_id = uid
        if uid <= min_update_id:
            continue

        msg = update.get("message") or update.get("edited_message") or {}
        msg_chat_id = str(msg.get("chat", {}).get("id", "")).strip()
        if msg_chat_id != expected_chat:
            continue

        msg_date = int(msg.get("date", 0))
        if sent_at_epoch > 0 and msg_date < sent_at_epoch:
            continue

        text = str(msg.get("text", "")).strip()
        if APPROVE_PATTERN.match(text):
            latest_match = text

    return latest_match, max_update_id


def upload_unpublished_photo(
    page_id: str,
    page_token: str,
    graph_version: str,
    image_path: Path,
) -> str:
    """Upload a single photo to /{FB_PAGE_ID}/photos with published=false."""
    from common import encode_multipart_formdata

    url = f"https://graph.facebook.com/{graph_version}/{page_id}/photos"
    body, content_type = encode_multipart_formdata(
        fields=[
            ("published", "false"),
            ("access_token", page_token),
        ],
        files=[("source", image_path)],
    )
    res = http_json(
        url,
        method="POST",
        data=body,
        headers={"Content-Type": content_type},
        timeout=120,
        redact_secrets=[page_token],
    )
    fbid = res.get("id")
    if not fbid:
        raise RuntimeError(f"Upload ảnh {image_path.name} không trả về media_fbid: {res}")
    return str(fbid)


def publish_album_post(
    page_id: str,
    page_token: str,
    graph_version: str,
    message: str,
    media_fbids: List[str],
) -> Dict[str, Any]:
    """Create a single multi-photo Album post via /{FB_PAGE_ID}/feed."""
    url = f"https://graph.facebook.com/{graph_version}/{page_id}/feed"
    form_fields: Dict[str, str] = {
        "message": message,
        "access_token": page_token,
    }
    for idx, fbid in enumerate(media_fbids):
        form_fields[f"attached_media[{idx}]"] = json.dumps({"media_fbid": fbid})

    encoded = urllib.parse.urlencode(form_fields).encode("utf-8")
    res = http_json(
        url,
        method="POST",
        data=encoded,
        headers={"Content-Type": "application/x-www-form-urlencoded; charset=utf-8"},
        timeout=60,
        redact_secrets=[page_token],
    )
    if not res.get("id"):
        raise RuntimeError(f"Đăng Album Facebook không trả về post id: {res}")
    return res


def get_post_permalink(post_id: str, page_token: str, graph_version: str) -> str:
    """Fetch permalink_url for the published post, with a safe fallback URL."""
    fallback = f"https://www.facebook.com/{post_id}"
    try:
        query = urllib.parse.urlencode(
            {"fields": "permalink_url", "access_token": page_token}
        )
        url = f"https://graph.facebook.com/{graph_version}/{post_id}?{query}"
        res = http_json(url, method="GET", timeout=30, redact_secrets=[page_token])
        return str(res.get("permalink_url") or fallback)
    except Exception:
        return fallback


def load_ordered_slides_from_state(post_dir: Path, state: Dict[str, Any]) -> List[Path]:
    """Use saved slide order from pending_post.json if valid; otherwise scan numerically."""
    saved_names = state.get("slides") or []
    if saved_names:
        resolved = [post_dir / name for name in saved_names if (post_dir / name).is_file()]
        if len(resolved) == len(saved_names):
            return resolved
    return sort_slides(post_dir)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Kiểm tra lệnh /duyet (hoặc ok) trên Telegram và đăng Album lên Facebook."
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Chỉ kiểm tra trạng thái pending_post.json, thứ tự ảnh và caption — không đăng Facebook.",
    )
    parser.add_argument(
        "--force-approve",
        action="store_true",
        help="Dùng khi test thủ công: bỏ qua bước kiểm tra getUpdates (không khuyến khích trên production).",
    )
    args = parser.parse_args()

    load_env_file()
    state = load_pending_state()
    if state.get("status") != "pending" or not state.get("post_dir"):
        print("Không có bài nào đang chờ duyệt trong pending_post.json.")
        return 0

    post_dir = resolve_post_dir(state["post_dir"])
    caption_name = state.get("caption_file", "caption.md")
    caption = extract_publishable_caption(post_dir / caption_name)
    slides = load_ordered_slides_from_state(post_dir, state)
    if not slides:
        raise RuntimeError(f"Không tìm thấy ảnh slide-*.png trong {post_dir}")

    print(f"Bài đang chờ duyệt: {state['post_dir']}")
    print(f"Thứ tự ảnh ({len(slides)} trang): {[p.name for p in slides]}")
    print(f"Độ dài caption: {len(caption)} ký tự")

    if args.dry_run:
        print("DRY RUN: Không gọi Facebook Graph API và không xóa trạng thái pending_post.json.")
        return 0

    import os

    graph_version = os.environ.get("FB_GRAPH_API_VERSION", DEFAULT_FB_GRAPH_VERSION).strip() or DEFAULT_FB_GRAPH_VERSION
    env = require_env(
        "TELEGRAM_BOT_TOKEN",
        "TELEGRAM_CHAT_ID",
        "FB_PAGE_ID",
        "FB_PAGE_ACCESS_TOKEN",
    )
    tg_token = env["TELEGRAM_BOT_TOKEN"]
    tg_chat_id = env["TELEGRAM_CHAT_ID"]
    fb_page_id = env["FB_PAGE_ID"]
    fb_page_token = env["FB_PAGE_ACCESS_TOKEN"]

    min_update_id = int(state.get("min_update_id", state.get("last_processed_update_id", 0)))
    sent_at_epoch = int(state.get("sent_at_epoch", 0))
    max_update_id = min_update_id

    if not args.force_approve:
        matched_cmd, max_update_id = find_approval_command(
            tg_token, tg_chat_id, min_update_id, sent_at_epoch
        )
        if not matched_cmd:
            print("Chưa nhận được lệnh /duyet hoặc ok mới từ Telegram. Giữ nguyên trạng thái chờ.")
            return 0
        print(f"Đã nhận lệnh duyệt từ Telegram: {matched_cmd!r}")

    # 1. Upload each slide as unpublished photo to collect media_fbid in exact order.
    media_fbids: List[str] = []
    for idx, slide_path in enumerate(slides, start=1):
        print(f"[{idx}/{len(slides)}] Đang upload {slide_path.name}...")
        fbid = upload_unpublished_photo(fb_page_id, fb_page_token, graph_version, slide_path)
        media_fbids.append(fbid)

    # 2. Publish single Album post to /{FB_PAGE_ID}/feed.
    print("Đang đăng Album lên Fanpage Du lịch Quảng Bình...")
    publish_res = publish_album_post(fb_page_id, fb_page_token, graph_version, caption, media_fbids)
    post_id = str(publish_res["id"])
    permalink = get_post_permalink(post_id, fb_page_token, graph_version)
    print(f"Đăng thành công! post_id={post_id} | link={permalink}")

    # 3. Notify Telegram.
    confirm_text = (
        "Đã đăng bài lên Fanpage Du lịch Quảng Bình thành công!\n"
        f"Link bài viết: {permalink}"
    )
    telegram_api_call(
        tg_token,
        "sendMessage",
        payload={
            "chat_id": str(tg_chat_id),
            "text": confirm_text,
            "disable_web_page_preview": False,
        },
    )

    # 4. Clear pending status while remembering last processed update_id to avoid replay.
    cleared_state = {
        "status": "idle",
        "post_dir": None,
        "last_processed_update_id": max_update_id,
        "last_published": {
            "post_dir": str(post_dir.relative_to(PROJECT_ROOT)),
            "post_id": post_id,
            "permalink": permalink,
            "slides_count": len(slides),
            "published_at": datetime.now(timezone.utc).isoformat(),
        },
    }
    save_pending_state(cleared_state, PENDING_STATE_FILE)
    print("Đã gửi xác nhận Telegram và xóa trạng thái chờ duyệt trong pending_post.json.")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"LỖI: {exc}", file=sys.stderr)
        raise SystemExit(1)
