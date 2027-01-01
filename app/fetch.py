"""Öffentliche Videos mit yt-dlp laden."""

from __future__ import annotations

from pathlib import Path

from yt_dlp import YoutubeDL

from app.config import cookies_path
from app.urls import source_label


def _opts(extra: dict | None = None) -> dict:
    opts = {
        "quiet": True,
        "no_warnings": True,
        "noprogress": True,
        "noplaylist": True,
        "restrictfilenames": False,
        "windowsfilenames": True,
        "retries": 3,
    }
    cookie = cookies_path()
    if cookie.is_file() and cookie.stat().st_size > 0:
        opts["cookiefile"] = str(cookie)
    if extra:
        opts.update(extra)
    return opts


def _friendly_error(exc: Exception) -> str:
    text = str(exc)
    lower = text.lower()
    if "login" in lower or "cookie" in lower or "sign in" in lower:
        return "Dieser Beitrag braucht eine Anmeldung. Lege in den Einstellungen eine cookies.txt ab."
    if "private" in lower:
        return "Dieses Video ist privat oder nicht öffentlich erreichbar."
    if "unsupported url" in lower:
        return "Dieser Link wird nicht unterstützt."
    if "http error 404" in lower or "not found" in lower:
        return "Das Video wurde nicht gefunden."
    return "Das Video konnte nicht geladen werden."


def probe(url: str) -> dict:
    try:
        with YoutubeDL(_opts({"skip_download": True})) as ydl:
            info = ydl.extract_info(url, download=False)
    except Exception as exc:  # yt-dlp wirft viele Fehlertypen
        raise RuntimeError(_friendly_error(exc)) from exc
    if not info:
        raise RuntimeError("Zu diesem Link gibt es keine Angaben.")
    if info.get("_type") == "playlist":
        entries = [item for item in (info.get("entries") or []) if item]
        if not entries:
            raise RuntimeError("In dieser Liste steckt kein Video.")
        info = entries[0]
    thumb = info.get("thumbnail") or ""
    thumbs = info.get("thumbnails") or []
    if not thumb and thumbs:
        thumb = thumbs[-1].get("url") or ""
    return {
        "id": str(info.get("id") or ""),
        "title": info.get("title") or "Video",
        "uploader": info.get("uploader") or info.get("channel") or info.get("creator") or "",
        "duration": float(info.get("duration") or 0),
        "thumbnail": thumb,
        "webpage_url": info.get("webpage_url") or url,
        "source": source_label(url),
        "ext": info.get("ext") or "",
    }


def download(url: str, workdir: Path) -> tuple[Path, dict]:
    workdir.mkdir(parents=True, exist_ok=True)
    outtmpl = str(workdir / "%(id)s.%(ext)s")
    try:
        with YoutubeDL(
            _opts(
                {
                    "outtmpl": outtmpl,
                    "format": "bv*+ba/b",
                    "merge_output_format": "mp4",
                }
            )
        ) as ydl:
            info = ydl.extract_info(url, download=True)
    except Exception as exc:
        raise RuntimeError(_friendly_error(exc)) from exc
    if info and info.get("_type") == "playlist":
        entries = [item for item in (info.get("entries") or []) if item]
        info = entries[0] if entries else info
    video_id = str((info or {}).get("id") or "")
    matches = sorted(workdir.glob(f"{video_id}.*")) if video_id else []
    files = [path for path in matches if path.is_file() and path.suffix.lower() not in {".json", ".jpg", ".png", ".webp", ".description"}]
    if not files:
        files = [path for path in workdir.iterdir() if path.is_file() and path.suffix.lower() in {".mp4", ".mkv", ".webm", ".mov", ".m4a", ".mp3"}]
    if not files:
        raise RuntimeError("Die Videodatei wurde nicht gespeichert.")
    files.sort(key=lambda path: path.stat().st_size, reverse=True)
    meta = {
        "id": video_id,
        "title": (info or {}).get("title") or "Video",
        "uploader": (info or {}).get("uploader") or (info or {}).get("channel") or "",
        "duration": float((info or {}).get("duration") or 0),
        "thumbnail": (info or {}).get("thumbnail") or "",
        "webpage_url": (info or {}).get("webpage_url") or url,
        "source": source_label(url),
    }
    return files[0], meta
