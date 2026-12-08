"""Generate assets/icon.ico for URLMapper (run once when the icon changes)."""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent
TARGET = ROOT / "assets" / "icon.ico"
SIZE = 512

BACKGROUND = (13, 17, 23, 255)
CARD_BORDER = (31, 42, 54, 255)
WHITE = (230, 237, 243, 255)
GREEN = (46, 230, 168, 255)
BLACK = (0, 0, 0, 255)
STROKE = 46
CAP = STROKE // 2

P0, P1, P2, P3, P4 = (112, 392), (112, 128), (256, 384), (400, 128), (400, 392)


def _stroke(draw: ImageDraw.ImageDraw, start, end, color) -> None:
    draw.line([start, end], fill=color, width=STROKE)
    for cx, cy in (start, end):
        draw.ellipse((cx - CAP, cy - CAP, cx + CAP, cy + CAP), fill=color)


def build() -> Image.Image:
    canvas = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    draw = ImageDraw.Draw(canvas)

    draw.rounded_rectangle(
        (18, 18, SIZE - 18, SIZE - 18),
        radius=112,
        fill=BACKGROUND,
        outline=CARD_BORDER,
        width=3,
    )

    # "M" route: left vertical white, first diagonal black, second diagonal green, right vertical white
    _stroke(draw, P0, P1, WHITE)
    _stroke(draw, P1, P2, BLACK)
    _stroke(draw, P2, P3, GREEN)
    _stroke(draw, P3, P4, WHITE)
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
