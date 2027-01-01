"""Download und Umwandlung im Hintergrund."""

from __future__ import annotations

import logging
import shutil
import threading
import uuid
from pathlib import Path

from app.config import FORMATS, download_dir, load_settings
from app.convert import convert_file
from app.fetch import download, probe
from app.history import add_entry
from app.names import output_name
from app.urls import extract_url

logger = logging.getLogger("dl-fuer-whatsapp")

_LOCK = threading.Lock()
_JOBS: dict[str, dict] = {}


def _set(job_id: str, **fields) -> dict:
    with _LOCK:
        job = _JOBS[job_id]
        job.update(fields)
        return dict(job)


def get_job(job_id: str) -> dict | None:
    with _LOCK:
        job = _JOBS.get(job_id)
        return dict(job) if job else None


def start_job(raw_url: str, fmt: str) -> dict:
    url = extract_url(raw_url)
    if fmt not in FORMATS:
        raise ValueError("Unbekanntes Format.")
    job_id = uuid.uuid4().hex[:12]
    job = {
        "id": job_id,
        "url": url,
        "format": fmt,
        "status": "queued",
        "step": "Wartet",
        "error": "",
        "title": "",
        "filename": "",
        "size": 0,
    }
    with _LOCK:
        _JOBS[job_id] = job
    thread = threading.Thread(target=_run, args=(job_id,), daemon=True)
    thread.start()
    return dict(job)


def _run(job_id: str) -> None:
    job = get_job(job_id)
    if not job:
        return
    work = download_dir() / ".tmp" / job_id
    try:
        _set(job_id, status="running", step="Angaben lesen")
        meta = probe(job["url"])
        _set(job_id, title=meta.get("title") or "Video", step="Video laden", source=meta.get("source") or "")
        src, meta = download(job["url"], work)
        settings = load_settings()
        fmt = job["format"]
        max_mb = settings["whatsapp_hq_max_mb"] if fmt == "whatsapp_hq" else settings["whatsapp_max_mb"]
        _set(job_id, step="Umwandeln", title=meta.get("title") or job.get("title") or "Video")
        download_dir().mkdir(parents=True, exist_ok=True)
        if fmt == "original":
            ext = src.suffix.lstrip(".") or "mp4"
        elif fmt == "audio":
            ext = "m4a"
        else:
            ext = "mp4"
        filename = output_name(meta.get("title") or "Video", fmt, ext)
        dest = download_dir() / filename
        if dest.exists():
            dest = download_dir() / f"{dest.stem}_{job_id}{dest.suffix}"
            filename = dest.name
        result = convert_file(src, dest, fmt, max_mb=max_mb)
        filename = result.name
        original_name = ""
        if settings["keep_original"] and fmt != "original":
            original_name = output_name(meta.get("title") or "Video", "original", src.suffix.lstrip(".") or "mp4")
            original_dest = download_dir() / original_name
            if original_dest.exists():
                original_dest = download_dir() / f"{original_dest.stem}_{job_id}{original_dest.suffix}"
                original_name = original_dest.name
            shutil.copy2(src, original_dest)
        size = result.stat().st_size
        entry = add_entry(
            {
                "id": job_id,
                "url": job["url"],
                "title": meta.get("title") or "Video",
                "uploader": meta.get("uploader") or "",
                "source": meta.get("source") or "",
                "format": fmt,
                "filename": filename,
                "original_filename": original_name,
                "size": size,
                "duration": meta.get("duration") or 0,
                "thumbnail": meta.get("thumbnail") or "",
            }
        )
        _set(
            job_id,
            status="done",
            step="Fertig",
            filename=filename,
            size=size,
            title=entry["title"],
            source=entry["source"],
            thumbnail=entry.get("thumbnail") or "",
        )
    except Exception as exc:
        logger.exception("Auftrag %s fehlgeschlagen", job_id)
        _set(job_id, status="error", step="Fehler", error=str(exc) or "Unbekannter Fehler")
    finally:
        shutil.rmtree(work, ignore_errors=True)
