"""Weboberfläche für Video-für-WhatsApp."""

from __future__ import annotations

import logging
import mimetypes
import os
from datetime import timedelta
from mimetypes import guess_type

from flask import Flask, Response, abort, jsonify, redirect, render_template, request, send_file, session, url_for
from werkzeug.middleware.proxy_fix import ProxyFix

from app.auth import current_user, login_user, logout_user, require_login, secret_key, session_payload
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
from app.ios_shortcut import ShortcutSignError, signed_shortcut
from app.jobs import get_job, start_job
from app.oidc import (
    OidcError,
    authorization_url,
    decode_id_token,
    discover,
    exchange_code,
    fetch_jwks,
    fetch_userinfo,
    new_pkce,
)
from app.urls import extract_url
from app.users import (
    authenticate,
    bind_oidc,
    change_own_password,
    create_user,
    delete_user,
    find_for_oidc,
    load_users,
    public_user,
    reset_password,
    update_user,
    users_exist,
)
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

    mimetypes.add_type("application/manifest+json", ".webmanifest")
    app = Flask(__name__)
    app.secret_key = secret_key()
    app.permanent_session_lifetime = timedelta(days=14)
    app.config["SESSION_COOKIE_HTTPONLY"] = True
    app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)

    @app.before_request
    def _guard():
        app.config["SESSION_COOKIE_SECURE"] = bool(request.is_secure)
        return require_login()

    @app.get("/health")
    def health():
        tools = tools_ok()
        return {
            "ok": True,
            "download_ok": download_dir().is_dir(),
            "ffmpeg": tools["ffmpeg"],
            "ffprobe": tools["ffprobe"],
            "version": APP_VERSION,
        }

    @app.get("/manifest.webmanifest")
    def manifest():
        return send_file(
            "static/manifest.webmanifest",
            mimetype="application/manifest+json",
            max_age=0,
        )

    @app.get("/sw.js")
    def service_worker():
        response = send_file("static/sw.js", mimetype="application/javascript", max_age=0)
        response.headers["Service-Worker-Allowed"] = "/"
        response.headers["Cache-Control"] = "no-store"
        return response

    @app.get("/")
    def index():
        return render_template("index.html", version=APP_VERSION)

    @app.route("/share", methods=["GET", "POST"])
    def share():
        return redirect(_share_target_url())

    @app.get("/ios-shortcut")
    def ios_shortcut():
        settings = load_settings()
        base = (settings.get("public_url") or request.url_root).rstrip("/")
        try:
            payload = signed_shortcut(base)
        except ShortcutSignError as exc:
            return Response(str(exc), status=502, mimetype="text/plain; charset=utf-8")
        return Response(
            payload,
            mimetype="application/x-apple-shortcut",
            headers={
                "Content-Disposition": "attachment; filename=Video-fuer-WhatsApp.shortcut",
                "Cache-Control": "no-store",
            },
        )

    @app.route("/setup", methods=["GET", "POST"])
    def setup():
        if users_exist():
            return redirect(url_for("login"))
        error = ""
        if request.method == "POST":
            try:
                user = create_user(
                    username=request.form.get("username") or "",
                    password=request.form.get("password") or "",
                    display_name=request.form.get("display_name") or "",
                    allow_password=True,
                    is_admin=True,
                )
                login_user(user)
                return redirect(url_for("index"))
            except ValueError as exc:
                error = str(exc)
        return render_template("setup.html", version=APP_VERSION, error=error)

    setup_post = setup

    @app.route("/login", methods=["GET", "POST"])
    def login():
        if not users_exist():
            return redirect(url_for("setup"))
        if current_user():
            return redirect(url_for("index"))
        settings = load_settings()
        error = ""
        next_url = _safe_next(request.values.get("next"))
        if request.method == "POST":
            try:
                user = authenticate(request.form.get("username") or "", request.form.get("password") or "")
                login_user(user)
                return redirect(next_url)
            except ValueError as exc:
                error = str(exc)
        return render_template(
            "login.html",
            version=APP_VERSION,
            error=error,
            next_url=next_url,
            oidc_enabled=bool(settings.get("oidc_enabled")),
        )

    login_post = login

    @app.post("/logout")
    def logout():
        logout_user()
        return redirect(url_for("login"))

    @app.get("/oidc/start")
    def oidc_start():
        settings = load_settings()
        if not settings.get("oidc_enabled"):
            return redirect(url_for("login"))
        try:
            meta = discover(settings.get("oidc_issuer") or "")
        except OidcError as exc:
            return render_template(
                "login.html",
                version=APP_VERSION,
                error=str(exc),
                next_url="/",
                oidc_enabled=True,
            )
        pkce = new_pkce()
        session["oidc"] = {
            "state": pkce["state"],
            "nonce": pkce["nonce"],
            "verifier": pkce["verifier"],
            "redirect_uri": _redirect_uri(settings),
            "next": _safe_next(request.args.get("next")),
        }
        return redirect(
            authorization_url(
                meta,
                client_id=settings.get("oidc_client_id") or "",
                redirect_uri=session["oidc"]["redirect_uri"],
                pkce=pkce,
            )
        )

    @app.get("/oidc/callback")
    def oidc_callback():
        settings = load_settings()
        stored = session.get("oidc") or {}
        error = request.args.get("error")
        if error:
            return _login_error("Pocket ID hat die Anmeldung abgebrochen.")
        if not stored or request.args.get("state") != stored.get("state"):
            return _login_error("Die Anmeldung passt nicht zu diesem Browser.")
        try:
            meta = discover(settings.get("oidc_issuer") or "")
            tokens = exchange_code(
                meta,
                code=request.args.get("code") or "",
                redirect_uri=stored.get("redirect_uri") or _redirect_uri(settings),
                client_id=settings.get("oidc_client_id") or "",
                client_secret=settings.get("oidc_client_secret") or "",
                verifier=stored.get("verifier") or "",
            )
            claims = decode_id_token(
                tokens["id_token"],
                fetch_jwks(meta),
                issuer=settings.get("oidc_issuer") or "",
                audience=settings.get("oidc_client_id") or "",
                nonce=stored.get("nonce") or "",
            )
            info = fetch_userinfo(meta, tokens.get("access_token") or "")
            claims = {**info, **claims}
        except OidcError as exc:
            return _login_error(str(exc))
        user = find_for_oidc(
            str(claims.get("sub") or ""),
            str(claims.get("email") or ""),
            str(claims.get("preferred_username") or claims.get("username") or ""),
        )
        next_url = _safe_next(stored.get("next"))
        session.pop("oidc", None)
        if not user or not user.get("enabled", True):
            return _login_error("Dieser Pocket-ID-Benutzer ist in Video-für-WhatsApp nicht angelegt.")
        bind_oidc(user, str(claims.get("sub") or ""))
        login_user(user)
        return redirect(next_url)

    @app.get("/api/session")
    def api_session():
        payload = session_payload()
        settings = load_settings()
        payload["oidc_enabled"] = bool(settings.get("oidc_enabled"))
        return jsonify(payload)

    @app.get("/api/users")
    def api_users():
        return jsonify({"items": [public_user(user) for user in load_users()]})

    @app.post("/api/users")
    def api_users_create():
        payload = request.get_json(silent=True) or {}
        try:
            user = create_user(
                username=str(payload.get("username") or ""),
                password=str(payload.get("password") or ""),
                display_name=str(payload.get("display_name") or ""),
                email=str(payload.get("email") or ""),
                allow_password=bool(payload.get("allow_password", True)),
                is_admin=bool(payload.get("is_admin")),
                enabled=bool(payload.get("enabled", True)),
                oidc_sub=str(payload.get("oidc_sub") or ""),
            )
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 400
        return jsonify(public_user(user))

    @app.post("/api/users/<user_id>")
    def api_users_update(user_id: str):
        payload = request.get_json(silent=True) or {}
        actor = current_user() or {}
        try:
            user = update_user(user_id, payload, actor_id=str(actor.get("id") or ""))
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 400
        return jsonify(public_user(user))

    @app.post("/api/users/<user_id>/password")
    def api_users_password(user_id: str):
        payload = request.get_json(silent=True) or {}
        actor = current_user() or {}
        try:
            user = reset_password(
                user_id,
                str(payload.get("password") or ""),
                actor_id=str(actor.get("id") or ""),
            )
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 400
        return jsonify(public_user(user))

    @app.post("/api/profile/password")
    def api_profile_password():
        actor = current_user()
        if not actor:
            return jsonify({"error": "Bitte anmelden", "login": True}), 401
        payload = request.get_json(silent=True) or {}
        try:
            user = change_own_password(
                str(actor.get("id") or ""),
                str(payload.get("current_password") or ""),
                str(payload.get("password") or ""),
            )
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 400
        return jsonify(public_user(user))

    @app.post("/api/users/<user_id>/delete")
    def api_users_delete(user_id: str):
        actor = current_user() or {}
        try:
            delete_user(user_id, actor_id=str(actor.get("id") or ""))
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 400
        return jsonify({"ok": True})

    @app.post("/api/oidc/test")
    def api_oidc_test():
        payload = request.get_json(silent=True) or {}
        issuer = str(payload.get("oidc_issuer") or load_settings().get("oidc_issuer") or "")
        try:
            meta = discover(issuer)
        except OidcError as exc:
            return jsonify({"error": str(exc)}), 400
        return jsonify({"ok": True, "issuer": meta.get("issuer") or issuer})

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
    settings["oidc_client_secret_set"] = bool(settings.get("oidc_client_secret"))
    settings["oidc_client_secret"] = ""
    user = current_user() or {}
    if not user.get("is_admin"):
        settings["oidc_issuer"] = ""
        settings["oidc_client_id"] = ""
        settings["oidc_client_secret_set"] = False
        settings["public_url"] = ""
        settings["cookies_set"] = False
        settings["download_dir"] = ""
    return settings


def _safe_next(value: str | None) -> str:
    text = (value or "/").strip()
    if not text.startswith("/") or text.startswith("//"):
        return "/"
    return text


def _share_target_url() -> str:
    values = {
        "url": (request.values.get("url") or "").strip(),
        "text": (request.values.get("text") or "").strip(),
        "title": (request.values.get("title") or "").strip(),
    }
    raw = values["url"] or values["text"] or values["title"]
    if not raw:
        return url_for("index")
    try:
        link = extract_url(raw)
    except ValueError:
        link = raw
    return url_for("index", url=link)


def _redirect_uri(settings: dict) -> str:
    public = (settings.get("public_url") or "").rstrip("/")
    if public:
        return public + "/oidc/callback"
    return request.url_root.rstrip("/") + "/oidc/callback"


def _login_error(message: str):
    settings = load_settings()
    return render_template(
        "login.html",
        version=APP_VERSION,
        error=message,
        next_url="/",
        oidc_enabled=bool(settings.get("oidc_enabled")),
    )


app = create_app()
