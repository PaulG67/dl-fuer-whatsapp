import pytest

from app.urls import extract_url, source_label


def test_extract_url_from_share_text():
    text = "Schau mal https://www.instagram.com/reel/AbCdEf/ und sag Bescheid."
    assert extract_url(text) == "https://www.instagram.com/reel/AbCdEf/"


def test_extract_url_rejects_local():
    with pytest.raises(ValueError):
        extract_url("http://127.0.0.1/video.mp4")


def test_extract_url_needs_link():
    with pytest.raises(ValueError):
        extract_url("kein link")


def test_source_label():
    assert source_label("https://www.instagram.com/reel/x/") == "Instagram"
    assert source_label("https://youtu.be/abc") == "YouTube"
    assert source_label("https://vm.tiktok.com/xyz") == "TikTok"
