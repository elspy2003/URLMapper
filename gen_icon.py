"""Generate assets/icon.ico for URLMapper (run once when the icon changes)."""

from __future__ import annotations

import math
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent
TARGET = ROOT / "assets" / "icon.ico"
SIZE = 512

BACKGROUND = (13, 17, 23, 255)
CARD_BORDER = (31, 42, 54, 255)
WHITE = (230, 237, 243, 255)
GREEN = (46, 230, 168, 255)
BLUE = (47, 129, 247, 255)


def _arrow(draw: ImageDraw.ImageDraw, start: tuple[float, float], end: tuple[float, float], width: int, color) -> None:
    draw.line([start, end], fill=color, width=width)
    angle = math.atan2(end[1] - start[1], end[0] - start[0])
    head = width * 2.0
    for sign in (1, -1):
        point = (
            end[0] - head * math.cos(angle - sign * math.pi / 6),
            end[1] - head * math.sin(angle - sign * math.pi / 6),
        )
        draw.line([end, point], fill=color, width=width)
    draw.polygon(
        [
            (end[0] + width * 0.4, end[1] + width * 0.4),
            (
                end[0] - head * math.cos(angle - math.pi / 6),
                end[1] - head * math.sin(angle - math.pi / 6),
            ),
            (
                end[0] - head * math.cos(angle + math.pi / 6),
                end[1] - head * math.sin(angle + math.pi / 6),
            ),
        ],
        fill=color,
    )


def build() -> Image.Image:
    canvas = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    draw = ImageDraw.Draw(canvas)

    draw.rounded_rectangle((18, 18, SIZE - 18, SIZE - 18), radius=112, fill=BACKGROUND, outline=CARD_BORDER, width=3)

    bar_x0, bar_x1 = 96, 416
    height = 56
    radius = height // 2
    draw.rounded_rectangle((bar_x0, 104, bar_x1, 104 + height), radius=radius, fill=WHITE)
    draw.rounded_rectangle((bar_x0, 200, bar_x1, 200 + height), radius=radius, fill=GREEN)
    draw.rounded_rectangle((bar_x0, 296, bar_x1, 296 + height), radius=radius, fill=WHITE)

    # redirect badge: blue disc with a white arrow
    cx, cy, radius_disc = 392, 396, 82
    draw.ellipse(
        (cx - radius_disc - 8, cy - radius_disc - 8, cx + radius_disc + 8, cy + radius_disc + 8),
        fill=BACKGROUND,
    )
    draw.ellipse((cx - radius_disc, cy - radius_disc, cx + radius_disc, cy + radius_disc), fill=BLUE)
    _arrow(draw, (cx - 40, cy + 42), (cx + 34, cy - 34), 18, WHITE)
    return canvas


def main() -> None:
    TARGET.parent.mkdir(parents=True, exist_ok=True)
    image = build()
    image.save(
        TARGET,
        format="ICO",
        sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)],
    )
    preview = ROOT / "assets" / "icon-preview.png"
    image.resize((256, 256), Image.LANCZOS).save(preview)
    print(f"icon written: {TARGET}")


if __name__ == "__main__":
    main()
