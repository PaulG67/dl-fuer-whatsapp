"""Pfade und Einstellungen. Die Web-UI speichert die Auswahl unter CONFIG_DIR."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

FORMATS = ("whatsapp", "whatsapp_hq", "mp4", "original", "audio")

DEFAULTS = {
    "default_format": "whatsapp",
    "whatsapp_max_mb": 16,
    "whatsapp_hq_max_mb": 64,
    "keep_original": False,
    "cookies_set": False,
    "oidc_enabled": False,
    "oidc_issuer": "",
    "oidc_client_id": "",
    "oidc_client_secret": "",
    "public_url": "",
}

SECRET_KEYS = ("oidc_client_secret",)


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


def _read_json(path: Path, fallback: Any = None) -> Any:
    if fallback is None:
        fallback = {}
    if not path.is_file():
        return fallback if not isinstance(fallback, dict) else dict(fallback)
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, json.JSONDecodeError):
        return fallback if not isinstance(fallback, dict) else dict(fallback)
    return data


def _write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)


def normalize_url(value: str) -> str:
    text = (value or "").strip().rstrip("/")
    if not text:
        return ""
    if "://" not in text:
        text = "http://" + text
    return text


def load_settings() -> dict:
    stored = _read_json(settings_path(), {})
    if not isinstance(stored, dict):
        stored = {}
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
    out["oidc_enabled"] = bool(stored.get("oidc_enabled"))
    out["oidc_issuer"] = normalize_url(str(stored.get("oidc_issuer") or ""))
    out["oidc_client_id"] = str(stored.get("oidc_client_id") or "").strip()
    out["oidc_client_secret"] = str(stored.get("oidc_client_secret") or "")
    out["public_url"] = normalize_url(str(stored.get("public_url") or ""))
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
    if "oidc_enabled" in payload:
        current["oidc_enabled"] = bool(payload["oidc_enabled"])
    if "oidc_issuer" in payload:
        current["oidc_issuer"] = normalize_url(str(payload.get("oidc_issuer") or ""))
    if "oidc_client_id" in payload:
        current["oidc_client_id"] = str(payload.get("oidc_client_id") or "").strip()
    if payload.get("oidc_client_secret"):
        current["oidc_client_secret"] = str(payload.get("oidc_client_secret") or "")
    if "public_url" in payload:
        current["public_url"] = normalize_url(str(payload.get("public_url") or ""))
    if current["oidc_enabled"] and (
        not current["oidc_issuer"] or not current["oidc_client_id"] or not current.get("oidc_client_secret")
    ):
        raise ValueError("Für Pocket ID braucht es Issuer, Client-ID und Client-Secret")
    config_dir().mkdir(parents=True, exist_ok=True)
    to_store = {
        "default_format": current["default_format"],
        "whatsapp_max_mb": current["whatsapp_max_mb"],
        "whatsapp_hq_max_mb": current["whatsapp_hq_max_mb"],
        "keep_original": current["keep_original"],
        "oidc_enabled": current["oidc_enabled"],
        "oidc_issuer": current["oidc_issuer"],
        "oidc_client_id": current["oidc_client_id"],
        "oidc_client_secret": current["oidc_client_secret"],
        "public_url": current["public_url"],
    }
    _write_json(settings_path(), to_store)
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
