"""Neutral placeholder product pictures for demo and seed catalogues.

Flat drawings of a garment shape on a tinted background, marked SAMPLE, so a
demo store never shows a photo of somebody else's product or trademark. They
are drawn here (no download, no third-party image host) and stored through
the normal upload path, like a staff upload.
"""

from __future__ import annotations

import io

from PIL import Image, ImageDraw, ImageFont

WIDTH, HEIGHT = 800, 1000

# Garment drawings in a 0..100 box (x, y), centred on the canvas.
SHAPES: dict[str, list[tuple[float, float]]] = {
    "tee": [(30, 18), (42, 14), (50, 19), (58, 14), (70, 18), (86, 32), (76, 41), (70, 36),
            (70, 86), (30, 86), (30, 36), (24, 41), (14, 32)],
    "hoodie": [(32, 20), (40, 8), (60, 8), (68, 20), (86, 36), (84, 84), (74, 84), (72, 40),
               (72, 88), (28, 88), (28, 40), (26, 84), (16, 84), (14, 36)],
    "sweatshirt": [(30, 16), (42, 13), (50, 17), (58, 13), (70, 16), (86, 36), (84, 84), (74, 84),
                   (72, 40), (72, 88), (28, 88), (28, 40), (26, 84), (16, 84), (14, 36)],
    "dress": [(38, 10), (44, 10), (50, 15), (56, 10), (62, 10), (64, 36), (80, 90), (20, 90), (36, 36)],
    "trouser": [(30, 10), (70, 10), (74, 90), (56, 90), (50, 34), (44, 90), (26, 90)],
    "jacket": [(30, 14), (44, 12), (50, 30), (56, 12), (70, 14), (88, 34), (86, 86), (74, 86),
               (72, 44), (72, 90), (28, 90), (28, 44), (26, 86), (14, 86), (12, 34)],
    "shoe": [(10, 62), (14, 44), (30, 40), (44, 50), (64, 56), (86, 60), (92, 70), (90, 76), (10, 76)],
    "bag": [(22, 36), (78, 36), (84, 86), (16, 86)],
}  # fmt: skip
HANDLE = [(36, 36), (38, 18), (62, 18), (64, 36)]  # bag handle (drawn as a line)


def _hex(colour: str) -> tuple[int, int, int]:
    colour = colour.lstrip("#")
    return int(colour[0:2], 16), int(colour[2:4], 16), int(colour[4:6], 16)


def _tint(rgb: tuple[int, int, int], amount: float) -> tuple[int, int, int]:
    return tuple(round(c + (255 - c) * amount) for c in rgb)  # type: ignore[return-value]


def render(kind: str, colour: str, *, label: str = "SAMPLE") -> bytes:
    """A PNG placeholder: the `kind` shape in `colour` on a pale tint of it."""
    rgb = _hex(colour)
    image = Image.new("RGB", (WIDTH, HEIGHT), _tint(rgb, 0.86))
    draw = ImageDraw.Draw(image)
    scale, left, top = 6.0, (WIDTH - 600) / 2, (HEIGHT - 600) / 2 - 40
    points = [(left + x * scale, top + y * scale) for x, y in SHAPES.get(kind, SHAPES["tee"])]
    draw.polygon(points, fill=rgb)
    if kind == "bag":
        handle = [(left + x * scale, top + y * scale) for x, y in HANDLE]
        draw.line(handle, fill=rgb, width=14, joint="curve")
    font = ImageFont.load_default(size=34)
    box = draw.textbbox((0, 0), label, font=font)
    draw.text(((WIDTH - (box[2] - box[0])) / 2, HEIGHT - 110), label, fill=(96, 96, 96), font=font)
    out = io.BytesIO()
    image.save(out, format="PNG", optimize=True)
    return out.getvalue()
