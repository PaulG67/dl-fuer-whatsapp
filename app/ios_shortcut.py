"""iPhone-Kurzbefehl, der Links aus dem Teilen-Menü in die App öffnet."""

from __future__ import annotations

import hashlib
import json
from xml.sax.saxutils import escape

import httpx

from app.config import config_dir

SHORTCUT_NAME = "Video-für-WhatsApp"
HUBSIGN_URL = "https://hubsign.routinehub.services/sign"
SHORTCUTY_URL = "https://sign.shortcuty.app/sign"


class ShortcutSignError(RuntimeError):
    """Der Kurzbefehl konnte nicht signiert werden."""


def shortcut_plist(app_url: str) -> bytes:
    base = (app_url or "").rstrip("/") + "/?text="
    name = SHORTCUT_NAME
    xml = f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>WFWorkflowClientVersion</key>
  <string>2607.0.2</string>
  <key>WFWorkflowMinimumClientVersion</key>
  <integer>900</integer>
  <key>WFWorkflowMinimumClientVersionString</key>
  <string>900</string>
  <key>WFWorkflowName</key>
  <string>{escape(name)}</string>
  <key>WFWorkflowIcon</key>
  <dict>
    <key>WFWorkflowIconStartColor</key>
    <integer>4282601983</integer>
    <key>WFWorkflowIconGlyphNumber</key>
    <integer>59511</integer>
  </dict>
  <key>WFWorkflowTypes</key>
  <array>
    <string>ActionExtension</string>
  </array>
  <key>WFWorkflowInputContentItemClasses</key>
  <array>
    <string>WFURLContentItem</string>
    <string>WFStringContentItem</string>
    <string>WFSafariWebPageContentItem</string>
    <string>WFRichTextContentItem</string>
  </array>
  <key>WFWorkflowImportQuestions</key>
  <array/>
  <key>WFWorkflowActions</key>
  <array>
    <dict>
      <key>WFWorkflowActionIdentifier</key>
      <string>is.workflow.actions.urlencode</string>
      <key>WFWorkflowActionParameters</key>
      <dict>
        <key>UUID</key>
        <string>A1B2C3D4-1111-4111-8111-000000000001</string>
        <key>WFEncodeMode</key>
        <string>Encode</string>
        <key>WFInput</key>
        <dict>
          <key>Value</key>
          <dict>
            <key>Type</key>
            <string>ExtensionInput</string>
          </dict>
          <key>WFSerializationType</key>
          <string>WFTextTokenAttachment</string>
        </dict>
      </dict>
    </dict>
    <dict>
      <key>WFWorkflowActionIdentifier</key>
      <string>is.workflow.actions.gettext</string>
      <key>WFWorkflowActionParameters</key>
      <dict>
        <key>UUID</key>
        <string>A1B2C3D4-1111-4111-8111-000000000002</string>
        <key>WFTextActionText</key>
        <dict>
          <key>Value</key>
          <dict>
            <key>attachmentsByRange</key>
            <dict>
              <key>{{{len(base)}, 1}}</key>
              <dict>
                <key>OutputName</key>
                <string>URL-encoded Text</string>
                <key>OutputUUID</key>
                <string>A1B2C3D4-1111-4111-8111-000000000001</string>
                <key>Type</key>
                <string>ActionOutput</string>
              </dict>
            </dict>
            <key>string</key>
            <string>{escape(base)}\ufffc</string>
          </dict>
          <key>WFSerializationType</key>
          <string>WFTextTokenString</string>
        </dict>
      </dict>
    </dict>
    <dict>
      <key>WFWorkflowActionIdentifier</key>
      <string>is.workflow.actions.openurl</string>
      <key>WFWorkflowActionParameters</key>
      <dict>
        <key>UUID</key>
        <string>A1B2C3D4-1111-4111-8111-000000000003</string>
        <key>WFInput</key>
        <dict>
          <key>Value</key>
          <dict>
            <key>OutputName</key>
            <string>Text</string>
            <key>OutputUUID</key>
            <string>A1B2C3D4-1111-4111-8111-000000000002</string>
            <key>Type</key>
            <string>ActionOutput</string>
          </dict>
          <key>WFSerializationType</key>
          <string>WFTextTokenAttachment</string>
        </dict>
      </dict>
    </dict>
  </array>
</dict>
</plist>
"""
    return xml.encode("utf-8")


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
    for signer in (_sign_hubsign, _sign_shortcuty):
        try:
            signed = signer(unsigned, name)
        except Exception as exc:
            errors.append(str(exc))
            continue
        if signed.startswith(b"AEA1"):
            return signed
        errors.append("Die Signaturantwort war kein signierter Kurzbefehl.")
    detail = errors[-1] if errors else "unbekannt"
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
