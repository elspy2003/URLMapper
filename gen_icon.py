"""Generate assets/icon.ico for URLMapper (run once when the icon changes)."""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent
TARGET = ROOT / "assets" / "icon.ico"
SIZE = 512


def _gradient(size: int, top: tuple[int, int, int], bottom: tuple[int, int, int]) -> Image.Image:
    image = Image.new("RGB", (size, size))
    pixels = image.load()
    for y in range(size):
        ratio = y / max(size - 1, 1)
        color = tuple(int(top[i] + (bottom[i] - top[i]) * ratio) for i in range(3))
        for x in range(size):
            pixels[x, y] = color
    return image


def build() -> Image.Image:
    canvas = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    background = _gradient(SIZE, (47, 127, 249), (24, 82, 200)).convert("RGBA")

    mask = Image.new("L", (SIZE, SIZE), 0)
    ImageDraw.Draw(mask).rounded_rectangle((20, 20, SIZE - 20, SIZE - 20), radius=110, fill=255)
    canvas.paste(background, (0, 0), mask)

    draw = ImageDraw.Draw(canvas)
    width = 46
    # the "M" as a route: bottom-left -> top-left -> bottom-middle -> top-right -> bottom-right
    points = [(112, 392), (112, 128), (256, 384), (400, 128), (400, 392)]
    draw.line(points, fill=(255, 255, 255, 255), width=width, joint="curve")
    for cx, cy in (points[0], points[-1]):
        draw.ellipse((cx - 34, cy - 34, cx + 34, cy + 34), fill=(255, 255, 255, 255))
    for cx, cy in (points[0], points[-1]):
        draw.ellipse((cx - 14, cy - 14, cx + 14, cy + 14), fill=(31, 95, 226, 255))
    return canvas


def main() -> None:
    TARGET.parent.mkdir(parents=True, exist_ok=True)
    image = build()
    image.save(TARGET, format="ICO", sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    preview = ROOT / "assets" / "icon-preview.png"
    image.resize((256, 256)).save(preview)
    print(f"icon written: {TARGET}")


if __name__ == "__main__":
    main()
