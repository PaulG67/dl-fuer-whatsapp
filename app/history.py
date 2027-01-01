"""Kurzer Verlauf der geladenen Videos."""

from __future__ import annotations

import json
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

from app.config import download_dir, history_path

_LOCK = threading.Lock()
_LIMIT = 80


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _load() -> list[dict]:
    path = history_path()
    if not path.is_file():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []
    return data if isinstance(data, list) else []


def _save(items: list[dict]) -> None:
    history_path().parent.mkdir(parents=True, exist_ok=True)
    history_path().write_text(json.dumps(items[:_LIMIT], indent=2), encoding="utf-8")


def list_history() -> list[dict]:
    with _LOCK:
        items = _load()
    out = []
    root = download_dir()
    for item in items:
        row = dict(item)
        name = row.get("filename") or ""
        path = root / name
        row["exists"] = bool(name) and path.is_file()
        row["size"] = path.stat().st_size if row["exists"] else row.get("size") or 0
        out.append(row)
    return out


def add_entry(entry: dict) -> dict:
    row = dict(entry)
    row.setdefault("created", _now())
    with _LOCK:
        items = [item for item in _load() if item.get("id") != row.get("id")]
        items.insert(0, row)
        _save(items)
    return row


def get_entry(job_id: str) -> dict | None:
    with _LOCK:
        for item in _load():
            if item.get("id") == job_id:
                return dict(item)
    return None


def delete_entry(job_id: str) -> bool:
    with _LOCK:
        items = _load()
        keep = []
        found = None
        for item in items:
            if item.get("id") == job_id:
                found = item
            else:
                keep.append(item)
        if not found:
            return False
        _save(keep)
    name = found.get("filename") or ""
    original = found.get("original_filename") or ""
    root = download_dir()
    for candidate in (name, original):
        if not candidate:
            continue
        path = (root / candidate).resolve()
        if path.is_file() and root.resolve() in path.parents:
            _unlink(path)
    return True


def _unlink(path: Path) -> None:
    last_error = None
    for _ in range(8):
        try:
            path.unlink()
            return
        except PermissionError as exc:
            last_error = exc
            time.sleep(0.05)
    if path.exists() and last_error:
        raise last_error


def file_for(job_id: str) -> Path | None:
    entry = get_entry(job_id)
    if not entry:
        return None
    name = entry.get("filename") or ""
    if not name or "/" in name or "\\" in name:
        return None
    path = (download_dir() / name).resolve()
    root = download_dir().resolve()
    if path.is_file() and root in path.parents:
        return path
    return None
