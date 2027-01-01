"""Pfade und Einstellungen. Die Web-UI speichert die Auswahl unter CONFIG_DIR."""

from __future__ import annotations

import json
import os
from pathlib import Path

FORMATS = ("whatsapp", "whatsapp_hq", "mp4", "original", "audio")

DEFAULTS = {
    "default_format": "whatsapp",
    "whatsapp_max_mb": 16,
    "whatsapp_hq_max_mb": 64,
    "keep_original": False,
    "cookies_set": False,
}


def download_dir() -> Path:
    return Path(os.environ.get("DOWNLOAD_DIR", "/downloads"))


def config_dir() -> Path:
    return Path(os.environ.get("CONFIG_DIR", "/config"))


def settings_path() -> Path:
    return config_dir() / "settings.json"


def cookies_path() -> Path:
    return config_dir() / "cookies.txt"


def history_path() -> Path:
    return config_dir() / "history.json"


def _read_json(path: Path) -> dict:
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return data if isinstance(data, dict) else {}


def load_settings() -> dict:
    stored = _read_json(settings_path())
    out = dict(DEFAULTS)
    if stored.get("default_format") in FORMATS:
        out["default_format"] = stored["default_format"]
    for key in ("whatsapp_max_mb", "whatsapp_hq_max_mb"):
        try:
            value = int(stored.get(key, out[key]))
        except (TypeError, ValueError):
            value = out[key]
        out[key] = min(512, max(4, value))
    if "keep_original" in stored:
        out["keep_original"] = bool(stored["keep_original"])
    out["cookies_set"] = cookies_path().is_file() and cookies_path().stat().st_size > 0
    return out


def save_settings(payload: dict) -> dict:
    current = load_settings()
    if payload.get("default_format") in FORMATS:
        current["default_format"] = payload["default_format"]
    for key in ("whatsapp_max_mb", "whatsapp_hq_max_mb"):
        if key in payload:
            try:
                current[key] = min(512, max(4, int(payload[key])))
            except (TypeError, ValueError) as exc:
                raise ValueError("Die Grösse muss eine Zahl in MB sein.") from exc
    if "keep_original" in payload:
        current["keep_original"] = bool(payload["keep_original"])
    config_dir().mkdir(parents=True, exist_ok=True)
    to_store = {
        "default_format": current["default_format"],
        "whatsapp_max_mb": current["whatsapp_max_mb"],
        "whatsapp_hq_max_mb": current["whatsapp_hq_max_mb"],
        "keep_original": current["keep_original"],
    }
    settings_path().write_text(json.dumps(to_store, indent=2), encoding="utf-8")
    return load_settings()


def save_cookies(text: str) -> None:
    body = (text or "").strip()
    if not body:
        raise ValueError("Die Cookie-Datei ist leer.")
    if "Netscape HTTP Cookie File" not in body and "\t" not in body:
        raise ValueError("Bitte eine cookies.txt im Netscape-Format einfügen.")
    config_dir().mkdir(parents=True, exist_ok=True)
    cookies_path().write_text(body + "\n", encoding="utf-8")


def clear_cookies() -> None:
    path = cookies_path()
    if path.exists():
        path.unlink()
