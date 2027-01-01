import time
from pathlib import Path

from app.main import create_app


def _client(tmp_path, monkeypatch):
    monkeypatch.setenv("DOWNLOAD_DIR", str(tmp_path / "downloads"))
    monkeypatch.setenv("CONFIG_DIR", str(tmp_path / "config"))
    return create_app().test_client()


def test_health_and_page(tmp_path, monkeypatch):
    client = _client(tmp_path, monkeypatch)
    health = client.get("/health")
    assert health.status_code == 200
    assert health.json["ok"] is True
    page = client.get("/")
    assert page.status_code == 200
    text = page.get_data(as_text=True)
    assert "Video-für-WhatsApp" in text
    assert "WhatsApp" in text


def test_settings_roundtrip(tmp_path, monkeypatch):
    client = _client(tmp_path, monkeypatch)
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


def test_rejects_bad_url(tmp_path, monkeypatch):
    client = _client(tmp_path, monkeypatch)
    response = client.post("/api/jobs", json={"url": "kein link", "format": "whatsapp"})
    assert response.status_code == 400


def test_job_with_mocks(tmp_path, monkeypatch):
    client = _client(tmp_path, monkeypatch)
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
