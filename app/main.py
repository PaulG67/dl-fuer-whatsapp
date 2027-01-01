"""Weboberfläche für Video-für-WhatsApp."""

from __future__ import annotations

import logging
import os
from mimetypes import guess_type

from flask import Flask, abort, jsonify, render_template, request, send_file

from app.config import (
    FORMATS,
    clear_cookies,
    config_dir,
    download_dir,
    load_settings,
    save_cookies,
    save_settings,
)
from app.convert import FORMAT_LABELS, tools_ok
from app.fetch import probe
from app.history import delete_entry, file_for, list_history
from app.jobs import get_job, start_job
from app.urls import extract_url
from app.version import APP_VERSION

logger = logging.getLogger("dl-fuer-whatsapp")


def create_app() -> Flask:
    logging.basicConfig(
        level=os.environ.get("LOG_LEVEL", "INFO"),
        format="%(asctime)s %(levelname)s %(message)s",
    )
    for path in (download_dir(), config_dir()):
        try:
            path.mkdir(parents=True, exist_ok=True)
        except OSError:
            logger.warning("Ordner nicht angelegt: %s", path)

    app = Flask(__name__)

    @app.get("/health")
    def health():
        tools = tools_ok()
        return {
            "ok": True,
            "download": str(download_dir()),
            "download_ok": download_dir().is_dir(),
            "ffmpeg": tools["ffmpeg"],
            "ffprobe": tools["ffprobe"],
            "version": APP_VERSION,
        }

    @app.get("/")
    def index():
        return render_template("index.html", version=APP_VERSION)

    @app.get("/api/settings")
    def get_settings():
        return jsonify(_public_settings())

    @app.post("/api/settings")
    def post_settings():
        payload = request.get_json(silent=True) or {}
        try:
            save_settings(payload)
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 400
        return jsonify(_public_settings())

    @app.post("/api/cookies")
    def post_cookies():
        if request.files.get("file"):
            text = request.files["file"].read().decode("utf-8", errors="replace")
        else:
            payload = request.get_json(silent=True) or {}
            text = payload.get("text") or request.get_data(as_text=True)
        try:
            save_cookies(text)
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 400
        return jsonify(_public_settings())

    @app.delete("/api/cookies")
    def delete_cookies():
        clear_cookies()
        return jsonify(_public_settings())

    @app.post("/api/probe")
    def api_probe():
        payload = request.get_json(silent=True) or {}
        try:
            url = extract_url(payload.get("url") or "")
            info = probe(url)
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 400
        except RuntimeError as exc:
            return jsonify({"error": str(exc)}), 400
        info["url"] = url
        return jsonify(info)

    @app.post("/api/jobs")
    def api_jobs():
        payload = request.get_json(silent=True) or {}
        settings = load_settings()
        fmt = payload.get("format") or settings["default_format"]
        try:
            job = start_job(payload.get("url") or "", fmt)
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 400
        return jsonify(job), 202

    @app.get("/api/jobs/<job_id>")
    def api_job(job_id: str):
        job = get_job(job_id)
        if not job:
            abort(404)
        return jsonify(job)

    @app.get("/api/history")
    def api_history():
        return jsonify({"items": list_history(), "formats": FORMAT_LABELS})

    @app.delete("/api/history/<job_id>")
    def api_history_delete(job_id: str):
        if not delete_entry(job_id):
            abort(404)
        return jsonify({"ok": True})

    @app.get("/api/files/<job_id>")
    def api_file(job_id: str):
        path = file_for(job_id)
        if not path:
            abort(404)
        mime = guess_type(path.name)[0] or "application/octet-stream"
        as_download = request.args.get("download") == "1"
        response = send_file(
            path,
            mimetype=mime,
            as_attachment=as_download,
            download_name=path.name,
            conditional=True,
            max_age=0,
        )
        response.headers["Cache-Control"] = "no-store"
        return response

    return app


def _public_settings() -> dict:
    settings = load_settings()
    settings["formats"] = FORMAT_LABELS
    settings["format_ids"] = list(FORMATS)
    settings["download_dir"] = str(download_dir())
    settings["version"] = APP_VERSION
    return settings


app = create_app()
