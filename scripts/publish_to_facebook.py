#!/usr/bin/env python3
"""Check Telegram for /duyet or ok approval and forward the post to Make.com Webhook.

Replaces direct Facebook Graph API publishing (no Meta Business Verification needed):
1. Read pending_post.json. Exit cleanly if no draft is waiting.
2. Call Telegram getUpdates and check messages from TELEGRAM_CHAT_ID sent AFTER the draft.
3. Only when the latest command is /duyet (or ok):
   - Build GitHub raw URL(s) for slide-*.png in exact numeric order.
   - POST JSON { caption, image_url, image_urls, ... } to MAKE_WEBHOOK_URL.
   - If SHEET_WEBHOOK_URL is configured, POST JSON to update Da_Dung_Chua = "Đã đăng".
   - Send confirmation to Telegram and clear pending status in pending_post.json.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from common import (
    PENDING_STATE_FILE,
    PROJECT_ROOT,
    extract_publishable_caption,
    load_env_file,
    load_pending_state,
    require_env,
    resolve_post_dir,
    save_pending_state,
    sort_slides,
    telegram_api_call,
)

APPROVE_PATTERN = re.compile(r"^(/duyet(@\w+)?|ok)$", re.IGNORECASE)
DEFAULT_GITHUB_REPO = "thanhtruonghoang/mote_dulichquangbinh"
DEFAULT_GITHUB_BRANCH = "main"


def _redact(text: str, secrets: List[str]) -> str:
    safe = text
    for secret in secrets:
        if secret:
            safe = safe.replace(secret, "***")
    return safe


def post_json_allow_text(
    url: str,
    payload: Dict[str, Any],
    *,
    timeout: int = 60,
    redact_secrets: Optional[List[str]] = None,
) -> Tuple[int, str]:
    """POST JSON and accept either JSON or plain-text 2xx responses (e.g. Make 'Accepted')."""
    secrets = redact_secrets or []
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=body,
        headers={
            "Content-Type": "application/json; charset=utf-8",
            "Accept": "application/json, text/plain, */*",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", errors="replace").strip()
            return int(resp.status), raw
    except urllib.error.HTTPError as exc:
        err_body = exc.read().decode("utf-8", errors="replace").strip()
        raise RuntimeError(
            f"HTTP {exc.code} khi gọi {_redact(url, secrets)}: {_redact(err_body, secrets)}"
        ) from None
    except urllib.error.URLError as exc:
        raise RuntimeError(
            f"Lỗi kết nối khi gọi {_redact(url, secrets)}: {_redact(str(exc.reason), secrets)}"
        ) from None


def detect_github_repo_and_branch() -> Tuple[str, str]:
    """Resolve owner/repo and branch for building raw.githubusercontent.com URLs."""
    repo = os.environ.get("GITHUB_REPOSITORY", "").strip()
    branch = os.environ.get("GITHUB_REF_NAME", "").strip()

    if not repo:
        try:
            remote = subprocess.check_output(
                ["git", "-C", str(PROJECT_ROOT), "remote", "get-url", "origin"],
                stderr=subprocess.DEVNULL,
                text=True,
            ).strip()
            m = re.search(r"github\.com[:/]([^/]+/[^/]+?)(?:\.git)?$", remote)
            if m:
                repo = m.group(1)
        except Exception:
            pass

    if not branch:
        try:
            branch = subprocess.check_output(
                ["git", "-C", str(PROJECT_ROOT), "rev-parse", "--abbrev-ref", "HEAD"],
                stderr=subprocess.DEVNULL,
                text=True,
            ).strip()
            if branch == "HEAD":
                branch = ""
        except Exception:
            pass

    return repo or DEFAULT_GITHUB_REPO, branch or DEFAULT_GITHUB_BRANCH


def build_raw_image_urls(post_dir: Path, slides: List[Path]) -> List[str]:
    """Build URL-encoded GitHub raw URLs for each slide image."""
    custom_base = os.environ.get("GITHUB_RAW_BASE_URL", "").strip().rstrip("/")
    if custom_base:
        base_url = custom_base
    else:
        repo, branch = detect_github_repo_and_branch()
        encoded_branch = urllib.parse.quote(branch, safe="")
        base_url = f"https://raw.githubusercontent.com/{repo}/{encoded_branch}"

    rel_dir = post_dir.relative_to(PROJECT_ROOT)
    urls: List[str] = []
    for slide_path in slides:
        parts = [urllib.parse.quote(p, safe="") for p in (*rel_dir.parts, slide_path.name)]
        urls.append(f"{base_url}/{'/'.join(parts)}")
    return urls


def extract_post_meta(caption_path: Path) -> Tuple[str, str]:
    """Read title and pillar code (if present) from caption.md for sheet logging."""
    raw = caption_path.read_text(encoding="utf-8", errors="replace")
    title = ""
    pillar = ""
    m_pillar = re.search(r"Mã tuyến:\**\s*`?(Q&A|RV|KN|TT)`?", raw)
    if m_pillar:
        pillar = m_pillar.group(1)
    m_title = re.search(r"^##\s+Tiêu đề.*?\n+\s*(.+)$", raw, flags=re.MULTILINE)
    if m_title:
        title = m_title.group(1).strip()
    return title, pillar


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


def load_ordered_slides_from_state(post_dir: Path, state: Dict[str, Any]) -> List[Path]:
    """Use saved slide order from pending_post.json if valid; otherwise scan numerically."""
    saved_names = state.get("slides") or []
    if saved_names:
        resolved = [post_dir / name for name in saved_names if (post_dir / name).is_file()]
        if len(resolved) == len(saved_names):
            return resolved
    return sort_slides(post_dir)


def update_sheet_status(
    sheet_webhook_url: str,
    *,
    post_rel: str,
    title: str,
    pillar: str,
    published_at: str,
) -> bool:
    """Call SHEET_WEBHOOK_URL to mark Da_Dung_Chua = 'Đã đăng' after Make succeeds."""
    if not sheet_webhook_url:
        print("Cảnh báo: Chưa cấu hình SHEET_WEBHOOK_URL — bỏ qua bước cập nhật Google Sheet.")
        return False

    payload = {
        "action": "mark_published",
        "post_dir": post_rel,
        "title": title,
        "pillar": pillar,
        "Da_Dung_Chua": "Đã đăng",
        "status": "Đã đăng",
        "published_at": published_at,
    }
    status_code, resp_text = post_json_allow_text(
        sheet_webhook_url,
        payload,
        timeout=60,
        redact_secrets=[sheet_webhook_url],
    )
    print(f"Đã gọi SHEET_WEBHOOK_URL (HTTP {status_code}): {resp_text[:120] or 'OK'}")
    return True


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Kiểm tra lệnh /duyet (hoặc ok) trên Telegram và gửi bài sang Make.com Webhook."
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Chỉ kiểm tra pending_post.json và in JSON sẽ gửi sang Make — không gọi webhook thật.",
    )
    parser.add_argument(
        "--force-approve",
        action="store_true",
        help="Dùng khi test thủ công: bỏ qua bước kiểm tra getUpdates.",
    )
    args = parser.parse_args()

    load_env_file()
    state = load_pending_state()
    if state.get("status") != "pending" or not state.get("post_dir"):
        print("Không có bài nào đang chờ duyệt trong pending_post.json.")
        return 0

    post_dir = resolve_post_dir(state["post_dir"])
    post_rel = str(post_dir.relative_to(PROJECT_ROOT))
    caption_name = state.get("caption_file", "caption.md")
    caption_path = post_dir / caption_name
    caption = extract_publishable_caption(caption_path)
    title, pillar = extract_post_meta(caption_path)
    slides = load_ordered_slides_from_state(post_dir, state)
    if not slides:
        raise RuntimeError(f"Không tìm thấy ảnh slide-*.png trong {post_dir}")

    image_urls = build_raw_image_urls(post_dir, slides)
    approved_at = datetime.now(timezone.utc).isoformat()

    make_payload: Dict[str, Any] = {
        "caption": caption,
        "image_url": image_urls[0],
        "image_urls": image_urls,
        "title": title,
        "pillar": pillar,
        "post_dir": post_rel,
        "slides_count": len(image_urls),
        "approved_at": approved_at,
    }

    print(f"Bài đang chờ duyệt: {post_rel}")
    print(f"Số ảnh ({len(image_urls)} trang): {[p.name for p in slides]}")
    print(f"Độ dài caption: {len(caption)} ký tự")

    if args.dry_run:
        print("\n--- XEM TRƯỚC JSON GỬI MAKE_WEBHOOK_URL (DRY RUN) ---")
        print(json.dumps(make_payload, ensure_ascii=False, indent=2))
        print("--- HẾT DRY RUN (không gọi Telegram/Make/Sheet, không xóa pending_post.json) ---")
        return 0

    env = require_env("TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID", "MAKE_WEBHOOK_URL")
    tg_token = env["TELEGRAM_BOT_TOKEN"]
    tg_chat_id = env["TELEGRAM_CHAT_ID"]
    make_webhook_url = env["MAKE_WEBHOOK_URL"]
    sheet_webhook_url = os.environ.get("SHEET_WEBHOOK_URL", "").strip()

    min_update_id = int(state.get("min_update_id", state.get("last_processed_update_id", 0)))
    sent_at_epoch = int(state.get("sent_at_epoch", 0))
    max_update_id = min_update_id
    matched_cmd = "manual_force_approve"

    if not args.force_approve:
        found_cmd, max_update_id = find_approval_command(
            tg_token, tg_chat_id, min_update_id, sent_at_epoch
        )
        if not found_cmd:
            print("Chưa nhận được lệnh /duyet hoặc ok mới từ Telegram. Giữ nguyên trạng thái chờ.")
            return 0
        matched_cmd = found_cmd
        print(f"Đã nhận lệnh duyệt từ Telegram: {matched_cmd!r}")

    make_payload["approved_command"] = matched_cmd

    # 1. Send caption + GitHub raw image URL(s) to Make.com Webhook.
    print("Đang gửi dữ liệu bài đăng sang MAKE_WEBHOOK_URL...")
    status_code, resp_text = post_json_allow_text(
        make_webhook_url,
        make_payload,
        timeout=60,
        redact_secrets=[make_webhook_url],
    )
    print(f"Gửi sang Make thành công (HTTP {status_code}): {resp_text[:120] or 'OK'}")

    # 2. Update Google Sheet column Da_Dung_Chua = "Đã đăng" via SHEET_WEBHOOK_URL.
    sheet_updated = False
    sheet_note = "Chưa cấu hình SHEET_WEBHOOK_URL."
    try:
        sheet_updated = update_sheet_status(
            sheet_webhook_url,
            post_rel=post_rel,
            title=title,
            pillar=pillar,
            published_at=approved_at,
        )
        if sheet_updated:
            sheet_note = 'Đã cập nhật Google Sheet: Da_Dung_Chua = "Đã đăng".'
    except Exception as exc:
        sheet_note = f"Cảnh báo cập nhật Sheet thất bại: {exc}"
        print(sheet_note, file=sys.stderr)

    # 3. Notify Telegram.
    confirm_text = (
        "Đã gửi bài sang Make.com để đăng lên Fanpage Du lịch Quảng Bình thành công!\n"
        f"Bài: {title or post_rel} ({len(image_urls)} ảnh)\n"
        f"{sheet_note}"
    )
    telegram_api_call(
        tg_token,
        "sendMessage",
        payload={
            "chat_id": str(tg_chat_id),
            "text": confirm_text,
            "disable_web_page_preview": True,
        },
    )

    # 4. Clear pending status while remembering last processed update_id to avoid replay.
    cleared_state = {
        "status": "idle",
        "post_dir": None,
        "last_processed_update_id": max_update_id,
        "last_published": {
            "post_dir": post_rel,
            "title": title,
            "via": "make_webhook",
            "slides_count": len(image_urls),
            "image_url": image_urls[0],
            "sheet_updated": sheet_updated,
            "published_at": approved_at,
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
