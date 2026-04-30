from family_calendar_import.telegram_bot import _guess_extension


def test_guess_extension_prefers_file_name_suffix():
    ext = _guess_extension("IMG_5542.HEIC", "image/heic", None)
    assert ext == ".heic"


def test_guess_extension_uses_mime_when_name_missing():
    ext = _guess_extension(None, "image/heic", None)
    assert ext in {".heic", ".heif"}


def test_guess_extension_falls_back_to_jpg():
    ext = _guess_extension(None, None, None)
    assert ext == ".jpg"
