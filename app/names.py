"""Dateinamen für gespeicherte Videos."""

from __future__ import annotations

import re
import unicodedata
from datetime import datetime

_BAD = re.compile(r"[^\w.\- äöüÄÖÜß]+", re.UNICODE)
_SPACE = re.compile(r"\s+")


def safe_stem(title: str, fallback: str = "video") -> str:
    text = unicodedata.normalize("NFKC", title or "").strip()
    text = _BAD.sub(" ", text)
    text = _SPACE.sub(" ", text).strip(" ._")
    if not text:
        text = fallback
    return text[:80]


def output_name(title: str, fmt: str, ext: str, when: datetime | None = None) -> str:
    stamp = (when or datetime.now()).strftime("%Y-%m-%d")
    stem = safe_stem(title)
    suffix = {
        "whatsapp": "whatsapp",
        "whatsapp_hq": "whatsapp-hq",
        "mp4": "mp4",
        "original": "original",
        "audio": "audio",
    }.get(fmt, fmt)
    clean_ext = ext.lstrip(".").lower() or "mp4"
    return f"{stamp}_{stem}_{suffix}.{clean_ext}"
