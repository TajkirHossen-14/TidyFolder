"""Generate TidyFolder icons. Original artwork drawn with Pillow."""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw

ASSETS = Path(__file__).resolve().parent.parent / "src" / "tidyfolder" / "assets"
SIZE = 512


def _lerp(first: tuple[int, int, int], second: tuple[int, int, int], factor: float) -> tuple[int, int, int]:
    return tuple(round(a + (b - a) * factor) for a, b in zip(first, second, strict=True))  # type: ignore[return-value]


def build_icon() -> Image.Image:
    image = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    top, bottom = (14, 116, 108), (8, 66, 62)
    for y in range(SIZE):
        draw.line([(0, y), (SIZE, y)], fill=(*_lerp(top, bottom, y / SIZE), 255))
    mask = Image.new("L", (SIZE, SIZE), 0)
    ImageDraw.Draw(mask).rounded_rectangle((40, 40, SIZE - 40, SIZE - 40), radius=110, fill=255)
    image.putalpha(mask)
    draw = ImageDraw.Draw(image)
    # Folder with a tab.
    draw.rounded_rectangle((118, 190, 394, 372), radius=28, fill=(247, 252, 251, 255))
    draw.rounded_rectangle((118, 150, 250, 220), radius=22, fill=(247, 252, 251, 255))
    draw.rectangle((118, 190, 394, 214), fill=(247, 252, 251, 255))
    # Sorted lines inside the folder.
    lines = [(170, 350), (248, 320), (326, 290)]
    for left, right in lines:
        draw.line([(left, 268), (right, 268)], fill=(13, 107, 100, 255), width=20)
        draw.line([(left, 310), (right, 310)], fill=(13, 107, 100, 110), width=20)
    # Small sparkle for the "tidy" touch.
    draw.ellipse((352, 128, 400, 176), fill=(251, 191, 36, 255))
    return image


def main() -> None:
    ASSETS.mkdir(parents=True, exist_ok=True)
    icon = build_icon()
    icon.save(ASSETS / "icon.png")
    icon.save(ASSETS / "icon.ico", sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    print(f"Wrote {ASSETS / 'icon.png'} and {ASSETS / 'icon.ico'}")


if __name__ == "__main__":
    main()
