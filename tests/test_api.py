import time
from pathlib import Path

from app.main import create_app


def _client(tmp_path, monkeypatch):
    monkeypatch.setenv("DOWNLOAD_DIR", str(tmp_path / "downloads"))
    monkeypatch.setenv("CONFIG_DIR", str(tmp_path / "config"))
    return create_app().test_client()


def _setup_admin(client):
    response = client.post(
        "/setup",
        data={"username": "admin", "password": "geheim123", "display_name": "Admin"},
        follow_redirects=False,
    )
    assert response.status_code in {302, 303}


def test_health_and_setup_gate(tmp_path, monkeypatch):
    client = _client(tmp_path, monkeypatch)
    health = client.get("/health")
    assert health.status_code == 200
    assert health.json["ok"] is True
    page = client.get("/", follow_redirects=False)
    assert page.status_code in {302, 303}
    assert "/setup" in page.headers["Location"]
    shared = client.get("/share?url=https://youtu.be/abcdefghijk", follow_redirects=False)
    assert shared.status_code in {302, 303}
    assert "/setup" in shared.headers["Location"]
    blocked = client.get("/api/settings")
    assert blocked.status_code == 401


def test_settings_roundtrip(tmp_path, monkeypatch):
    client = _client(tmp_path, monkeypatch)
    _setup_admin(client)
    saved = client.post(
        "/api/settings",
        json={"default_format": "mp4", "whatsapp_max_mb": 12, "keep_original": True},
    )
    assert saved.status_code == 200
    assert saved.json["default_format"] == "mp4"
    assert saved.json["whatsapp_max_mb"] == 12
    assert saved.json["keep_original"] is True
    again = client.get("/api/settings")
    assert again.json["default_format"] == "mp4"
    page = client.get("/")
    assert page.status_code == 200
    html = page.get_data(as_text=True)
    assert "Video-für-WhatsApp" in html
    assert "viewport-fit=cover" in html
    assert "/static/styles.css" in html
    assert "/static/app.js" in html
    assert ">Teilen<" in html
    assert "An WhatsApp teilen" not in html
    css = client.get("/static/styles.css")
    assert css.status_code == 200
    assert b"--accent: #0f7d96" in css.data
    manifest = client.get("/manifest.webmanifest")
    assert manifest.status_code == 200
    body = manifest.get_data(as_text=True)
    assert "standalone" in body
    assert "share_target" in body
    shared = client.get("/share?text=Schau+https://www.instagram.com/reel/AbCdEf/", follow_redirects=False)
    assert shared.status_code in {302, 303}
    assert "instagram.com/reel/AbCdEf" in shared.headers["Location"]
    from app.ios_shortcut import shortcut_plist
    import plistlib

    shortcut_xml = shortcut_plist("https://video.example.com")
    workflow = plistlib.loads(shortcut_xml)
    actions = workflow["WFWorkflowActions"]
    assert actions[0]["WFWorkflowActionIdentifier"] == "is.workflow.actions.gettext"
    assert actions[0]["WFWorkflowActionParameters"]["WFTextActionText"]["Value"]["attachmentsByRange"]["{0, 1}"]["Type"] == "ExtensionInput"
    assert b"/share?text=" in shortcut_xml
    assert b"is.workflow.actions.openurl" in shortcut_xml
    opened = client.get(shared.headers["Location"])
    assert opened.status_code == 200
    monkeypatch.setattr("app.main.signed_shortcut", lambda _url: b"AEA1signed-shortcut")
    shortcut = client.get("/ios-shortcut")
    assert shortcut.status_code == 200
    assert shortcut.data.startswith(b"AEA1")
    page = client.get("/")
    html = page.get_data(as_text=True)
    assert "iPhone-Kurzbefehl" in html
    assert "Signierten Kurzbefehl laden" in html
    assert "Bitte warten. Der Kurzbefehl wird signiert" in html


def test_rejects_bad_url(tmp_path, monkeypatch):
    client = _client(tmp_path, monkeypatch)
    _setup_admin(client)
    response = client.post("/api/jobs", json={"url": "kein link", "format": "whatsapp"})
    assert response.status_code == 400


def test_password_login_can_be_disabled(tmp_path, monkeypatch):
    client = _client(tmp_path, monkeypatch)
    _setup_admin(client)
    created = client.post(
        "/api/users",
        json={
            "username": "lesen",
            "password": "geheim123",
            "allow_password": True,
            "email": "lesen@example.com",
        },
    )
    assert created.status_code == 200
    user_id = created.get_json()["id"]
    disabled = client.post(f"/api/users/{user_id}", json={"allow_password": False})
    assert disabled.status_code == 200
    client.post("/logout")
    denied = client.post("/login", data={"username": "lesen", "password": "geheim123"})
    assert denied.status_code == 200
    assert "Pocket ID" in denied.get_data(as_text=True)
    ok = client.post("/login", data={"username": "admin", "password": "geheim123"}, follow_redirects=False)
    assert ok.status_code in {302, 303}
    client.post("/logout")
    blocked = client.get("/share?url=https://youtu.be/abcdefghijk", follow_redirects=False)
    assert blocked.status_code in {302, 303}
    assert "/login" in blocked.headers["Location"]
    assert "youtu.be" in blocked.headers["Location"]


def test_job_with_mocks(tmp_path, monkeypatch):
    client = _client(tmp_path, monkeypatch)
    _setup_admin(client)
    downloads = Path(tmp_path / "downloads")

    def fake_probe(url):
        return {
            "id": "abc",
            "title": "Testclip",
            "uploader": "Kanal",
            "duration": 2,
            "thumbnail": "",
            "webpage_url": url,
            "source": "YouTube",
        }

    def fake_download(url, workdir):
        workdir.mkdir(parents=True, exist_ok=True)
        src = workdir / "abc.mp4"
        src.write_bytes(b"fake-video")
        return src, fake_probe(url)

    def fake_convert(src, dest, fmt, max_mb=16):
        dest.write_bytes(b"converted")
        return dest

    monkeypatch.setattr("app.jobs.probe", fake_probe)
    monkeypatch.setattr("app.jobs.download", fake_download)
    monkeypatch.setattr("app.jobs.convert_file", fake_convert)

    started = client.post(
        "/api/jobs",
        json={"url": "https://youtu.be/abcdefghijk", "format": "whatsapp"},
    )
    assert started.status_code == 202
    job_id = started.json["id"]
    job = None
    for _ in range(40):
        job = client.get(f"/api/jobs/{job_id}").json
        if job["status"] in {"done", "error"}:
            break
        time.sleep(0.05)
    assert job["status"] == "done"
    assert job["filename"].endswith(".mp4")
    history = client.get("/api/history").json["items"]
    assert history[0]["title"] == "Testclip"
    file_res = client.get(f"/api/files/{job_id}?download=1")
    assert file_res.status_code == 200
    assert file_res.data == b"converted"
    file_res.close()
    deleted = client.delete(f"/api/history/{job_id}")
    assert deleted.status_code == 200
    assert not list(downloads.glob("*.mp4"))
