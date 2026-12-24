"""Shared helpers for Du Lich Quang Binh fanpage automation scripts.

Uses Python standard library only so scripts run cleanly on both macOS and
GitHub Actions without extra pip dependencies.
"""

from __future__ import annotations

import json
import mimetypes
import os
import re
import urllib.error
import urllib.parse
import urllib.request
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

PROJECT_ROOT = Path(__file__).resolve().parent.parent
POSTS_DIR = PROJECT_ROOT / "bai-dang"
DRAFTS_DIR = PROJECT_ROOT / "ban-nhap"
PENDING_STATE_FILE = PROJECT_ROOT / "pending_post.json"
SENT_HISTORY_FILE = PROJECT_ROOT / "sent_history.json"
DEFAULT_FB_GRAPH_VERSION = "v21.0"
SLIDE_PATTERN = re.compile(r"^slide-(\d+)\.png$", re.IGNORECASE)


def load_env_file(env_path: Optional[Path] = None) -> None:
    """Load simple KEY=VALUE pairs from .env without overriding existing env vars."""
    path = env_path or (PROJECT_ROOT / ".env")
    if not path.is_file():
        return

    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        if key.startswith("export "):
            key = key[len("export ") :].strip()
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
            value = value[1:-1]
        if key and key not in os.environ:
            os.environ[key] = value


def require_env(*names: str) -> Dict[str, str]:
    """Return required environment variables or raise a clear Vietnamese error."""
    values: Dict[str, str] = {}
    missing: List[str] = []
    for name in names:
        val = os.environ.get(name, "").strip()
        if not val:
            missing.append(name)
        else:
            values[name] = val
    if missing:
        raise RuntimeError(
            "Thiếu biến môi trường bắt buộc: "
            + ", ".join(missing)
            + ". Hãy khai báo trong .env (khi test trên máy) hoặc GitHub Secrets."
        )
    return values


def sort_slides(post_dir: Path) -> List[Path]:
    """Return slide-*.png files sorted by numeric slide index (01, 02, ...)."""
    matched: List[Tuple[int, str, Path]] = []
    for item in post_dir.iterdir():
        if not item.is_file():
            continue
        m = SLIDE_PATTERN.match(item.name)
        if m:
            matched.append((int(m.group(1)), item.name.lower(), item))
    matched.sort(key=lambda t: (t[0], t[1]))
    return [t[2] for t in matched]


def find_latest_post_dir(posts_root: Path = POSTS_DIR) -> Path:
    """Find the newest publishable post directory in bai-dang/ (never ban-nhap/)."""
    if not posts_root.is_dir():
        raise FileNotFoundError(f"Không tìm thấy thư mục bài đăng: {posts_root}")

    candidates: List[Path] = []
    for child in posts_root.iterdir():
        if not child.is_dir():
            continue
        if (child / "caption.md").is_file() and sort_slides(child):
            candidates.append(child)

    if not candidates:
        raise FileNotFoundError(
            f"Không tìm thấy thư mục bài hợp lệ (có caption.md và slide-*.png) trong {posts_root}"
        )

    # Prefer newest YYYY-MM-DD-slug name; tie-break by modification time.
    candidates.sort(key=lambda p: (p.name, p.stat().st_mtime), reverse=True)
    return candidates[0]


def resolve_post_dir(explicit_path: Optional[str] = None) -> Path:
    """Resolve an explicit post directory or pick the latest folder in bai-dang/."""
    if not explicit_path:
        return find_latest_post_dir()

    candidate = Path(explicit_path)
    if not candidate.is_absolute():
        candidate = PROJECT_ROOT / candidate
    candidate = candidate.resolve()

    if not candidate.is_dir():
        raise FileNotFoundError(f"Không tìm thấy thư mục bài đăng: {candidate}")
    # Guardrail: never silently publish from ban-nhap/
    if "ban-nhap" in candidate.parts:
        raise RuntimeError(
            f"Từ chối xử lý tự động thư mục nhạy cảm trong ban-nhap/: {candidate}. "
            "Hãy tự kiểm tra và chuyển sang bai-dang/ nếu quyết định đăng."
        )
    if not (candidate / "caption.md").is_file():
        raise FileNotFoundError(f"Thiếu file caption.md trong {candidate}")
    if not sort_slides(candidate):
        raise FileNotFoundError(f"Thiếu ảnh slide-*.png trong {candidate}")
    return candidate


def extract_publishable_caption(caption_path: Path) -> str:
    """Extract only the public Facebook caption from caption.md.

    If a '## Caption đăng Fanpage' section exists, only that section is returned
    so internal notes ('## Thông tin nội bộ...') never leak onto Facebook.
    """
    raw = caption_path.read_text(encoding="utf-8")
    heading_match = re.search(
        r"^##\s+Caption\s+đăng\s+Fanpage\s*$",
        raw,
        flags=re.IGNORECASE | re.MULTILINE,
    )
    if not heading_match:
        return raw.strip()

    remainder = raw[heading_match.end() :]
    next_heading = re.search(r"^##\s+", remainder, flags=re.MULTILINE)
    section = remainder[: next_heading.start()] if next_heading else remainder
    cleaned = section.strip()
    if not cleaned:
        raise ValueError(f"Mục '## Caption đăng Fanpage' trong {caption_path} đang trống.")
    return cleaned


def load_pending_state(state_file: Path = PENDING_STATE_FILE) -> Dict[str, Any]:
    """Read pending_post.json if present, otherwise return empty dict."""
    if not state_file.is_file():
        return {}
    try:
        return json.loads(state_file.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"File trạng thái {state_file} bị lỗi JSON: {exc}") from exc


def save_pending_state(state: Dict[str, Any], state_file: Path = PENDING_STATE_FILE) -> None:
    """Atomically write pending_post.json with UTF-8 encoding."""
    tmp_path = state_file.with_suffix(".json.tmp")
    tmp_path.write_text(
        json.dumps(state, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    tmp_path.replace(state_file)


def load_sent_history(history_file: Path = SENT_HISTORY_FILE) -> Dict[str, Any]:
    """Read sent_history.json tracking posts already sent or excluded from resending."""
    if not history_file.is_file():
        return {"sent_posts": [], "entries": []}
    try:
        data = json.loads(history_file.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            return {"sent_posts": [], "entries": []}
        data.setdefault("sent_posts", [])
        data.setdefault("entries", [])
        return data
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"File lịch sử {history_file} bị lỗi JSON: {exc}") from exc


def record_sent_post(
    post_rel: str,
    *,
    reason: str = "sent_to_telegram",
    timestamp: Optional[str] = None,
    history_file: Path = SENT_HISTORY_FILE,
) -> None:
    """Add a post directory to sent_history.json so send_to_telegram never re-sends it."""
    from datetime import datetime, timezone

    data = load_sent_history(history_file)
    sent_posts: List[str] = list(data.get("sent_posts", []))
    entries: List[Dict[str, Any]] = list(data.get("entries", []))
    if post_rel not in sent_posts:
        sent_posts.append(post_rel)
        entries.append(
            {
                "post_dir": post_rel,
                "recorded_at": timestamp or datetime.now(timezone.utc).isoformat(),
                "reason": reason,
            }
        )
    data["sent_posts"] = sent_posts
    data["entries"] = entries

    tmp_path = history_file.with_suffix(".json.tmp")
    tmp_path.write_text(
        json.dumps(data, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    tmp_path.replace(history_file)


def find_latest_unsent_post_dir(
    posts_root: Path = POSTS_DIR,
    history_file: Path = SENT_HISTORY_FILE,
    pending_file: Path = PENDING_STATE_FILE,
) -> Optional[Path]:
    """Find newest publishable post in bai-dang/ not yet sent or currently pending."""
    if not posts_root.is_dir():
        return None

    history = load_sent_history(history_file)
    already_sent = set(history.get("sent_posts", []))
    pending = load_pending_state(pending_file)
    if pending.get("status") == "pending" and pending.get("post_dir"):
        already_sent.add(str(pending["post_dir"]))

    candidates: List[Path] = []
    for child in posts_root.iterdir():
        if not child.is_dir():
            continue
        rel = str(child.resolve().relative_to(PROJECT_ROOT))
        if rel in already_sent:
            continue
        if (child / "caption.md").is_file() and sort_slides(child):
            candidates.append(child)

    if not candidates:
        return None
    candidates.sort(key=lambda p: (p.name, p.stat().st_mtime), reverse=True)
    return candidates[0]


def encode_multipart_formdata(
    fields: List[Tuple[str, str]],
    files: List[Tuple[str, Path]],
) -> Tuple[bytes, str]:
    """Build multipart/form-data request body using only the Python stdlib."""
    boundary = f"----QBAutoBoundary{uuid.uuid4().hex}"
    chunks: List[bytes] = []

    for name, value in fields:
        chunks.append(f"--{boundary}\r\n".encode("utf-8"))
        chunks.append(
            f'Content-Disposition: form-data; name="{name}"\r\n\r\n'.encode("utf-8")
        )
        chunks.append(str(value).encode("utf-8"))
        chunks.append(b"\r\n")

    for field_name, file_path in files:
        content_type = mimetypes.guess_type(file_path.name)[0] or "application/octet-stream"
        data = file_path.read_bytes()
        chunks.append(f"--{boundary}\r\n".encode("utf-8"))
        chunks.append(
            (
                f'Content-Disposition: form-data; name="{field_name}"; '
                f'filename="{file_path.name}"\r\n'
                f"Content-Type: {content_type}\r\n\r\n"
            ).encode("utf-8")
        )
        chunks.append(data)
        chunks.append(b"\r\n")

    chunks.append(f"--{boundary}--\r\n".encode("utf-8"))
    body = b"".join(chunks)
    return body, f"multipart/form-data; boundary={boundary}"


def http_json(
    url: str,
    *,
    method: str = "GET",
    data: Optional[bytes] = None,
    headers: Optional[Dict[str, str]] = None,
    timeout: int = 60,
    redact_secrets: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """Perform an HTTP request and return decoded JSON without leaking secrets on error."""
    req = urllib.request.Request(url, data=data, headers=headers or {}, method=method)

    def _redact(text: str) -> str:
        safe = text
        for secret in redact_secrets or []:
            if secret:
                safe = safe.replace(secret, "***")
        return safe

    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            return json.loads(raw) if raw else {}
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(
            f"HTTP {exc.code} khi gọi {_redact(url)}: {_redact(body)}"
        ) from None
    except urllib.error.URLError as exc:
        raise RuntimeError(f"Lỗi kết nối khi gọi {_redact(url)}: {_redact(str(exc.reason))}") from None


def telegram_api_call(
    token: str,
    method: str,
    *,
    payload: Optional[Dict[str, Any]] = None,
    fields: Optional[List[Tuple[str, str]]] = None,
    files: Optional[List[Tuple[str, Path]]] = None,
    timeout: int = 60,
) -> Dict[str, Any]:
    """Call a Telegram Bot API method and return the JSON response."""
    url = f"https://api.telegram.org/bot{token}/{method}"
    if files is not None:
        body, content_type = encode_multipart_formdata(fields or [], files)
        headers = {"Content-Type": content_type}
        res = http_json(url, method="POST", data=body, headers=headers, timeout=timeout, redact_secrets=[token])
    elif payload is not None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        headers = {"Content-Type": "application/json; charset=utf-8"}
        res = http_json(url, method="POST", data=body, headers=headers, timeout=timeout, redact_secrets=[token])
    else:
        res = http_json(url, method="GET", timeout=timeout, redact_secrets=[token])

    if not res.get("ok"):
        raise RuntimeError(f"Telegram API {method} trả về lỗi: {res}")
    return res


def split_telegram_text(text: str, max_len: int = 3900) -> List[str]:
    """Split long text cleanly on line boundaries under Telegram's 4096-char limit."""
    if len(text) <= max_len:
        return [text]
    chunks: List[str] = []
    current: List[str] = []
    current_len = 0
    for line in text.splitlines(keepends=True):
        if len(line) > max_len:
            if current:
                chunks.append("".join(current).rstrip())
                current, current_len = [], 0
            for i in range(0, len(line), max_len):
                chunks.append(line[i : i + max_len])
            continue
        if current_len + len(line) > max_len and current:
            chunks.append("".join(current).rstrip())
            current, current_len = [], 0
        current.append(line)
        current_len += len(line)
    if current:
        chunks.append("".join(current).rstrip())
    return chunks


def get_latest_telegram_update_id(token: str) -> int:
    """Return the highest pending Telegram update_id so old commands are ignored."""
    try:
        res = telegram_api_call(token, "getUpdates", payload={"limit": 100, "timeout": 0})
        updates = res.get("result", [])
        if not updates:
            return 0
        return max(int(u.get("update_id", 0)) for u in updates)
    except Exception:
        return 0
