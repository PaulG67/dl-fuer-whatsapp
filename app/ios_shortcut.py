"""iPhone-Kurzbefehl, der Links aus dem Teilen-Menü in die App öffnet."""

from __future__ import annotations

import hashlib
import json
import plistlib

import httpx

from app.config import config_dir

SHORTCUT_NAME = "Video-für-WhatsApp"
HUBSIGN_URL = "https://hubsign.routinehub.services/sign"
SHORTCUTY_URL = "https://sign.shortcuty.app/sign"

_INPUT_UUID = "A1B2C3D4-1111-4111-8111-000000000001"
_ENCODE_UUID = "A1B2C3D4-1111-4111-8111-000000000002"
_URL_UUID = "A1B2C3D4-1111-4111-8111-000000000003"


class ShortcutSignError(RuntimeError):
    """Der Kurzbefehl konnte nicht signiert werden."""


def _token_text(*parts) -> dict:
    string = ""
    ranges: dict[str, dict] = {}
    for part in parts:
        if isinstance(part, str):
            string += part
            continue
        ranges[f"{{{len(string)}, 1}}"] = part
        string += "\ufffc"
    value: dict = {"string": string}
    if ranges:
        value["attachmentsByRange"] = ranges
    return {"Value": value, "WFSerializationType": "WFTextTokenString"}


def shortcut_plist(app_url: str) -> bytes:
    base = (app_url or "").rstrip("/") + "/share?text="
    workflow = {
        "WFWorkflowClientVersion": "2607.0.2",
        "WFWorkflowMinimumClientVersion": 900,
        "WFWorkflowMinimumClientVersionString": "900",
        "WFWorkflowName": SHORTCUT_NAME,
        "WFWorkflowIcon": {
            "WFWorkflowIconStartColor": 4282601983,
            "WFWorkflowIconGlyphNumber": 59511,
        },
        "WFWorkflowTypes": ["ActionExtension"],
        "WFWorkflowInputContentItemClasses": [
            "WFURLContentItem",
            "WFStringContentItem",
            "WFSafariWebPageContentItem",
            "WFRichTextContentItem",
            "WFArticleContentItem",
        ],
        "WFWorkflowImportQuestions": [],
        "WFWorkflowHasShortcutInputVariables": True,
        "WFWorkflowNoInputBehavior": {
            "Name": "WFWorkflowNoInputBehaviorAskForInput",
            "Parameters": {"WFWorkflowInputContentItemClass": "WFURLContentItem"},
        },
        "WFWorkflowActions": [
            {
                "WFWorkflowActionIdentifier": "is.workflow.actions.gettext",
                "WFWorkflowActionParameters": {
                    "UUID": _INPUT_UUID,
                    "CustomOutputName": "Geteilter Text",
                    "WFTextActionText": _token_text({"Type": "ExtensionInput"}),
                },
            },
            {
                "WFWorkflowActionIdentifier": "is.workflow.actions.urlencode",
                "WFWorkflowActionParameters": {
                    "UUID": _ENCODE_UUID,
                    "CustomOutputName": "Kodierter Text",
                    "WFEncodeMode": "Encode",
                    "WFInput": _token_text(
                        {
                            "Type": "ActionOutput",
                            "OutputUUID": _INPUT_UUID,
                            "OutputName": "Geteilter Text",
                        }
                    ),
                },
            },
            {
                "WFWorkflowActionIdentifier": "is.workflow.actions.gettext",
                "WFWorkflowActionParameters": {
                    "UUID": _URL_UUID,
                    "CustomOutputName": "App-URL",
                    "WFTextActionText": _token_text(
                        base,
                        {
                            "Type": "ActionOutput",
                            "OutputUUID": _ENCODE_UUID,
                            "OutputName": "Kodierter Text",
                        },
                    ),
                },
            },
            {
                "WFWorkflowActionIdentifier": "is.workflow.actions.openurl",
                "WFWorkflowActionParameters": {
                    "WFInput": _token_text(
                        {
                            "Type": "ActionOutput",
                            "OutputUUID": _URL_UUID,
                            "OutputName": "App-URL",
                        }
                    ),
                },
            },
        ],
    }
    return plistlib.dumps(workflow, fmt=plistlib.FMT_XML)


def signed_shortcut(app_url: str) -> bytes:
    unsigned = shortcut_plist(app_url)
    cache = _cache_path(unsigned)
    if cache.is_file():
        data = cache.read_bytes()
        if data.startswith(b"AEA1"):
            return data
    signed = sign_shortcut(unsigned, SHORTCUT_NAME)
    try:
        cache.parent.mkdir(parents=True, exist_ok=True)
        cache.write_bytes(signed)
    except OSError:
        pass
    return signed


def sign_shortcut(unsigned: bytes, name: str) -> bytes:
    errors: list[str] = []
    for signer in (_sign_hubsign, _sign_hubsign, _sign_shortcuty):
        try:
            signed = signer(unsigned, name)
        except Exception as exc:
            errors.append(str(exc))
            continue
        if signed.startswith(b"AEA1"):
            return signed
        errors.append("Die Signaturantwort war kein signierter Kurzbefehl.")
    detail = "; ".join(errors) if errors else "unbekannt"
    raise ShortcutSignError("Der Kurzbefehl konnte nicht signiert werden: " + detail)


def _cache_path(unsigned: bytes):
    digest = hashlib.sha256(unsigned).hexdigest()[:16]
    return config_dir() / f"ios-shortcut-{digest}.shortcut"


def _sign_hubsign(unsigned: bytes, name: str) -> bytes:
    return _post_json(
        HUBSIGN_URL,
        {"shortcutName": name, "shortcut": unsigned.decode("utf-8")},
        extra_headers={
            "Origin": "https://routinehub.co",
            "Referer": "https://routinehub.co/",
            "User-Agent": "cherri/1.3.2",
        },
    )


def _sign_shortcuty(unsigned: bytes, name: str) -> bytes:
    return _post_json(
        SHORTCUTY_URL,
        {"shortcutName": name, "shortcut": unsigned.decode("utf-8")},
        extra_headers={"User-Agent": "Video-fuer-WhatsApp"},
    )


def _post_json(url: str, payload: dict, extra_headers: dict[str, str]) -> bytes:
    headers = {"Content-Type": "application/json", "Accept": "application/octet-stream"}
    headers.update(extra_headers)
    try:
        response = httpx.post(url, content=json.dumps(payload), headers=headers, timeout=45.0)
    except httpx.HTTPError as exc:
        raise ShortcutSignError(str(exc)) from exc
    if response.status_code != 200:
        raise ShortcutSignError(f"{url} antwortete mit {response.status_code}")
    return response.content
