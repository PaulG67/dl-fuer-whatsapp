"""Links aus eingefügtem Text holen und prüfen."""

from __future__ import annotations

import re
from urllib.parse import urlparse

_URL = re.compile(r"https?://[^\s<>\"']+", re.IGNORECASE)
_TRAIL = ".,);]>\"'"


def extract_url(text: str) -> str:
    raw = (text or "").strip()
    if not raw:
        raise ValueError("Bitte einen Link einfügen.")
    match = _URL.search(raw)
    if not match:
        raise ValueError("Darin steckt kein gültiger Link.")
    url = match.group(0).rstrip(_TRAIL)
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise ValueError("Nur http- und https-Links sind erlaubt.")
    host = parsed.hostname or ""
    if host in {"localhost", "127.0.0.1", "::1"} or host.endswith(".local"):
        raise ValueError("Lokale Adressen werden nicht geladen.")
    return url


def source_label(url: str) -> str:
    host = (urlparse(url).hostname or "").lower()
    mapping = (
        ("instagram.com", "Instagram"),
        ("tiktok.com", "TikTok"),
        ("youtube.com", "YouTube"),
        ("youtu.be", "YouTube"),
        ("facebook.com", "Facebook"),
        ("fb.watch", "Facebook"),
        ("twitter.com", "X"),
        ("x.com", "X"),
        ("vimeo.com", "Vimeo"),
        ("reddit.com", "Reddit"),
    )
    for needle, label in mapping:
        if host == needle or host.endswith("." + needle):
            return label
    return host or "Link"
