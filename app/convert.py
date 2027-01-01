"""Videos mit ffmpeg in wählbare Formate bringen."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

FORMAT_LABELS = {
    "whatsapp": "WhatsApp",
    "whatsapp_hq": "WhatsApp hohe Qualität",
    "mp4": "MP4 hohe Qualität",
    "original": "Original",
    "audio": "Nur Ton",
}


def ffmpeg_bin() -> str:
    found = shutil.which("ffmpeg")
    if not found:
        raise RuntimeError("ffmpeg fehlt. Im Docker-Image ist es enthalten.")
    return found


def ffprobe_bin() -> str:
    found = shutil.which("ffprobe")
    if not found:
        raise RuntimeError("ffprobe fehlt. Im Docker-Image ist es enthalten.")
    return found


def tools_ok() -> dict:
    return {
        "ffmpeg": bool(shutil.which("ffmpeg")),
        "ffprobe": bool(shutil.which("ffprobe")),
    }


def probe_media(path: Path) -> dict:
    cmd = [
        ffprobe_bin(),
        "-v",
        "error",
        "-show_entries",
        "format=duration,size,format_name:stream=codec_type,codec_name,width,height,avg_frame_rate",
        "-of",
        "json",
        str(path),
    ]
    result = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip() or "Die Datei konnte nicht gelesen werden.")
    data = json.loads(result.stdout or "{}")
    streams = data.get("streams") or []
    video = next((s for s in streams if s.get("codec_type") == "video"), {})
    audio = next((s for s in streams if s.get("codec_type") == "audio"), {})
    fmt = data.get("format") or {}
    duration = float(fmt.get("duration") or 0)
    return {
        "duration": duration,
        "size": int(fmt.get("size") or path.stat().st_size),
        "format_name": fmt.get("format_name") or "",
        "video_codec": video.get("codec_name") or "",
        "audio_codec": audio.get("codec_name") or "",
        "width": int(video.get("width") or 0),
        "height": int(video.get("height") or 0),
        "has_video": bool(video),
        "has_audio": bool(audio),
    }


def whatsapp_video_kbps(duration: float, max_bytes: int, audio_kbps: int = 96) -> int:
    seconds = duration if duration > 1 else 30.0
    budget = max_bytes * 8 * 0.90
    audio_bits = audio_kbps * 1000 * seconds
    video_bits = max(budget - audio_bits, 220_000 * seconds)
    kbps = int(video_bits / seconds / 1000)
    return max(220, min(kbps, 2800))


def _run(cmd: list[str]) -> None:
    result = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if result.returncode != 0:
        err = (result.stderr or result.stdout or "ffmpeg ist fehlgeschlagen.").strip()
        raise RuntimeError(err.splitlines()[-1] if err else "ffmpeg ist fehlgeschlagen.")


def _scale_filter(max_w: int, max_h: int) -> str:
    return (
        f"scale=w='min({max_w},iw)':h='min({max_h},ih)':force_original_aspect_ratio=decrease,"
        "scale=trunc(iw/2)*2:trunc(ih/2)*2,fps=30"
    )


def _already_whatsapp(info: dict, max_bytes: int) -> bool:
    names = info.get("format_name") or ""
    return (
        info.get("has_video")
        and info.get("video_codec") == "h264"
        and (not info.get("has_audio") or info.get("audio_codec") == "aac")
        and "mp4" in names
        and info.get("size", 0) <= max_bytes
        and info.get("width", 0) <= 1280
        and info.get("height", 0) <= 1280
    )


def convert_file(
    src: Path,
    dest: Path,
    fmt: str,
    *,
    max_mb: int = 16,
) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    info = probe_media(src)
    if fmt == "original":
        if src.resolve() != dest.resolve():
            shutil.copy2(src, dest)
        return dest
    if fmt == "audio":
        target = dest.with_suffix(".m4a")
        _run(
            [
                ffmpeg_bin(),
                "-y",
                "-i",
                str(src),
                "-vn",
                "-c:a",
                "aac",
                "-b:a",
                "160k",
                "-movflags",
                "+faststart",
                str(target),
            ]
        )
        return target
    if fmt == "mp4":
        target = dest.with_suffix(".mp4")
        _run(
            [
                ffmpeg_bin(),
                "-y",
                "-i",
                str(src),
                "-c:v",
                "libx264",
                "-preset",
                "veryfast",
                "-crf",
                "20",
                "-pix_fmt",
                "yuv420p",
                "-c:a",
                "aac",
                "-b:a",
                "160k",
                "-movflags",
                "+faststart",
                str(target),
            ]
        )
        return target

    max_bytes = max_mb * 1024 * 1024
    target = dest.with_suffix(".mp4")
    if _already_whatsapp(info, max_bytes) and src.suffix.lower() == ".mp4":
        if src.resolve() != target.resolve():
            shutil.copy2(src, target)
        return target

    max_w, max_h = (1280, 720) if fmt == "whatsapp_hq" else (1280, 720)
    if fmt == "whatsapp" and info.get("duration", 0) > 90:
        max_w, max_h = 854, 480
    audio_kbps = 128 if fmt == "whatsapp_hq" else 96
    video_kbps = whatsapp_video_kbps(info.get("duration") or 0, max_bytes, audio_kbps)

    def encode(kbps: int, width: int, height: int) -> None:
        _run(
            [
                ffmpeg_bin(),
                "-y",
                "-i",
                str(src),
                "-vf",
                _scale_filter(width, height),
                "-c:v",
                "libx264",
                "-preset",
                "veryfast",
                "-profile:v",
                "main",
                "-level",
                "3.1",
                "-pix_fmt",
                "yuv420p",
                "-b:v",
                f"{kbps}k",
                "-maxrate",
                f"{kbps}k",
                "-bufsize",
                f"{kbps * 2}k",
                "-c:a",
                "aac",
                "-b:a",
                f"{audio_kbps}k",
                "-ac",
                "2",
                "-ar",
                "44100",
                "-movflags",
                "+faststart",
                str(target),
            ]
        )

    encode(video_kbps, max_w, max_h)
    if target.stat().st_size > max_bytes:
        encode(max(180, int(video_kbps * 0.75)), 854, 480)
    if target.stat().st_size > max_bytes:
        encode(max(140, int(video_kbps * 0.55)), 640, 360)
    return target
