import shutil
import subprocess
from pathlib import Path

import pytest

from app.convert import convert_file, probe_media, tools_ok, whatsapp_video_kbps

pytestmark = pytest.mark.skipif(not tools_ok()["ffmpeg"] or not tools_ok()["ffprobe"], reason="ffmpeg fehlt")


def _sample(path: Path) -> Path:
    subprocess.run(
        [
            shutil.which("ffmpeg"),
            "-y",
            "-f",
            "lavfi",
            "-i",
            "testsrc=size=640x360:rate=25:duration=2",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=1000:duration=2",
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            "-shortest",
            str(path),
        ],
        check=True,
        capture_output=True,
    )
    return path


def test_whatsapp_bitrate_stays_in_range():
    kbps = whatsapp_video_kbps(30, 16 * 1024 * 1024)
    assert 220 <= kbps <= 2800


def test_convert_whatsapp_and_audio(tmp_path):
    src = _sample(tmp_path / "src.mp4")
    video = convert_file(src, tmp_path / "out.mp4", "whatsapp", max_mb=16)
    info = probe_media(video)
    assert info["video_codec"] == "h264"
    assert info["audio_codec"] == "aac"
    assert info["size"] < 16 * 1024 * 1024

    audio = convert_file(src, tmp_path / "ton.m4a", "audio")
    audio_info = probe_media(audio)
    assert audio_info["has_video"] is False
    assert audio_info["audio_codec"] == "aac"
