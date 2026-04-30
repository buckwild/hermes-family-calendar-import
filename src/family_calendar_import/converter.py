from __future__ import annotations

import os
import pathlib
import tempfile
from typing import Tuple

from PIL import Image
from pillow_heif import register_heif_opener

register_heif_opener()

SUPPORTED_HEIC_EXTENSIONS = {".heic", ".heif"}


def ensure_supported_format(photo_path: str | os.PathLike[str]) -> str:
    """Convert HEIC/HEIF files to JPEG, return path to supported file."""
    path = pathlib.Path(photo_path)
    if path.suffix.lower() not in SUPPORTED_HEIC_EXTENSIONS:
        return str(path)

    with Image.open(path) as img:
        img = img.convert("RGB")
        fd, temp_path = tempfile.mkstemp(suffix=".jpg", prefix="calendar-converted-")
        os.close(fd)
        img.save(temp_path, format="JPEG", quality=95)
        return temp_path
