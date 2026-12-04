"""Генерирует resources/app.ico — иконку MarkPlayer (флажок-закладка).

Запуск:  python tools/make_icon.py
Иконка встраивается в exe при сборке PyInstaller.
"""

from __future__ import annotations

import os
from PIL import Image, ImageDraw

SIZE = 256
BG = (47, 49, 54)          # цвет окна по умолчанию
FLAG = (74, 158, 255)      # акцент (прогресс-бар)
NOTE = (255, 82, 82)       # красный акцент метки


def rounded_mask(size: int, radius: int) -> Image.Image:
    mask = Image.new("L", (size, size), 0)
    d = ImageDraw.Draw(mask)
    d.rounded_rectangle([0, 0, size - 1, size - 1], radius=radius, fill=255)
    return mask


def build() -> Image.Image:
    img = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    layer = Image.new("RGBA", (SIZE, SIZE), BG)
    img.paste(layer, (0, 0), rounded_mask(SIZE, 56))
    d = ImageDraw.Draw(img)

    # дорожка-волна (звуковая) снизу
    import math
    base_y = SIZE * 0.74
    xs = range(24, SIZE - 24, 4)
    pts = [(x, base_y + 16 * math.sin((x / 24))) for x in xs]
    d.line(pts, fill=FLAG, width=8, joint="curve")

    # флажок-закладка сверху слева
    fx, fy, fw, fh = 60, 44, 60, 96
    d.polygon([(fx, fy), (fx + fw, fy), (fx + fw, fy + fh),
               (fx + fw / 2, fy + fh - 26), (fx, fy + fh)], fill=NOTE)

    # буква M внутри флага
    d.line([(fx + 16, fy + 66), (fx + 16, fy + 30), (fx + 30, fy + 52),
            (fx + 44, fy + 30), (fx + 44, fy + 66)], fill=(255, 255, 255),
           width=7, joint="curve")
    return img


def main() -> None:
    here = os.path.dirname(os.path.abspath(__file__))
    out_dir = os.path.join(os.path.dirname(here), "resources")
    os.makedirs(out_dir, exist_ok=True)
    ico = os.path.join(out_dir, "app.ico")
    img = build()
    img.save(ico, format="ICO",
             sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    print("wrote", ico)


if __name__ == "__main__":
    main()
