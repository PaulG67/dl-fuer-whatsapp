from datetime import datetime

from app.names import output_name, safe_stem


def test_safe_stem_strips_bad_chars():
    assert safe_stem('Reel: Hallo / Welt?') == "Reel Hallo Welt"


def test_output_name():
    name = output_name("Sommer Reel", "whatsapp", "mp4", datetime(2027, 1, 1))
    assert name == "2027-01-01_Sommer Reel_whatsapp.mp4"
