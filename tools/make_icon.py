"""Собирает resources/app.ico и resources/app.icns из исходных PNG в resources/icon.

Знак не рисуется кодом: берётся готовое изображение (512 px) и перекодируется
в многоразмерные ICO (Windows) и ICNS (macOS). Запуск:  python tools/make_icon.py
Иконки встраиваются в сборку PyInstaller и показываются в окне.
"""

from __future__ import annotations

import os

from PIL import Image

SOURCE_NAME = "512.png"
ICO_SIZES = (16, 24, 32, 48, 64, 128, 256)
ICNS_SIZES = (16, 32, 64, 128, 256, 512)
BASE_SIZE = 256


def build(path: str) -> Image.Image:
    """Открывает исходник и приводит его к 256×256 (Pillow сам сделает мелкие размеры)."""
    image = Image.open(path).convert("RGBA")
    return image.resize((BASE_SIZE, BASE_SIZE), Image.Resampling.LANCZOS)


def main() -> None:
    here = os.path.dirname(os.path.abspath(__file__))
    root = os.path.dirname(here)
    source = os.path.join(root, "resources", "icon", SOURCE_NAME)
    out_dir = os.path.join(root, "resources")
    os.makedirs(out_dir, exist_ok=True)

    ico = os.path.join(out_dir, "app.ico")
    build(source).save(ico, format="ICO", sizes=[(s, s) for s in ICO_SIZES])
    print("wrote", ico)

    icns = os.path.join(out_dir, "app.icns")
    Image.open(source).convert("RGBA").save(
        icns, format="ICNS", sizes=[(s, s) for s in ICNS_SIZES]
    )
    print("wrote", icns)


if __name__ == "__main__":
    main()
