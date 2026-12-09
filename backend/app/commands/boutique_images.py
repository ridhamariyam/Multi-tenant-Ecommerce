"""Drawn placeholder pictures for the demo boutique: garments, banners, a lookbook cover.

Everything is drawn here with Pillow (no photos, no download, no third-party
image), so the demo never shows somebody else's product or trademark. Each
garment gets a gold woven border like Kerala kasavu, on a soft tint of its
colour, and is marked SAMPLE.
"""

from __future__ import annotations

import io
import math

from PIL import Image, ImageDraw, ImageFont

GOLD = (201, 164, 92)
INK = (90, 74, 64)

# Garment outlines in a 0..100 box; "band" is the edge that gets the gold border.
SHAPES: dict[str, list[tuple[float, float]]] = {
    # A saree draped over a stand: pleats at the bottom, pallu over the shoulder.
    "saree": [(40, 8), (60, 8), (66, 22), (74, 30), (70, 52), (78, 92), (22, 92), (32, 52), (30, 24)],
    # A long kurta with side slits.
    "kurta": [(36, 10), (44, 8), (50, 14), (56, 8), (64, 10), (82, 26), (76, 34), (68, 28), (68, 90),
              (54, 90), (50, 80), (46, 90), (32, 90), (32, 28), (24, 34), (18, 26)],
    # A folded set mundu: a neat stack.
    "mundu": [(16, 40), (84, 40), (88, 78), (12, 78)],
    # A dupatta folded over a hanger: one wide drape, drawn by _dupatta().
    "dupatta": [(26, 22), (74, 22), (76, 86), (24, 86)],
    # A girl's frock.
    "frock": [(40, 14), (46, 12), (50, 16), (54, 12), (60, 14), (62, 34), (80, 82), (20, 82), (38, 34)],
    # A jhumka earring: hook, dome, bead fringe drawn on top.
    "jhumka": [(50, 22), (64, 44), (70, 60), (30, 60), (36, 44)],
    # A potli bag.
    "potli": [(38, 30), (62, 30), (76, 58), (70, 84), (30, 84), (24, 58)],
}  # fmt: skip


def _rgb(colour: str) -> tuple[int, int, int]:
    colour = colour.lstrip("#")
    return int(colour[0:2], 16), int(colour[2:4], 16), int(colour[4:6], 16)


def _mix(a: tuple[int, int, int], b: tuple[int, int, int], t: float) -> tuple[int, int, int]:
    return tuple(round(x + (y - x) * t) for x, y in zip(a, b))  # type: ignore[return-value]


def _gradient(size: tuple[int, int], top: tuple[int, int, int], bottom: tuple[int, int, int]) -> Image.Image:
    width, height = size
    image = Image.new("RGB", size, top)
    draw = ImageDraw.Draw(image)
    for y in range(height):
        draw.line([(0, y), (width, y)], fill=_mix(top, bottom, y / max(1, height - 1)))
    return image


def _png(image: Image.Image, fmt: str = "PNG") -> bytes:
    out = io.BytesIO()
    image.save(out, format=fmt, optimize=True)
    return out.getvalue()


def _woven_band(draw: ImageDraw.ImageDraw, x0: float, y0: float, x1: float, y1: float, colour=GOLD) -> None:
    """A gold border with small diamonds, like a kasavu edge."""
    draw.rectangle([x0, y0, x1, y1], fill=colour)
    h = y1 - y0
    step = max(10.0, h * 1.6)
    x = x0 + step / 2
    dark = _mix(colour, (120, 80, 30), 0.45)
    while x < x1:
        draw.polygon([(x, y0 + h * 0.2), (x + h * 0.3, y0 + h / 2), (x, y1 - h * 0.2), (x - h * 0.3, y0 + h / 2)], fill=dark)
        x += step


def _dupatta(image: Image.Image, left: float, top: float, scale: float, rgb: tuple[int, int, int]) -> None:
    """A sheer dupatta folded over a hanger: hook and bar, a diagonal fold,
    gold borders on both hanging ends, and tassels along the hem."""
    p = lambda x, y: (left + x * scale, top + y * scale)  # noqa: E731
    draw = ImageDraw.Draw(image)
    # Hanger: hook and bar.
    draw.arc([*p(46, 6), *p(54, 16)], 180, 450, fill=INK, width=max(2, int(scale * 0.9)))
    draw.line([p(50, 16), p(50, 20)], fill=INK, width=max(2, int(scale * 0.9)))
    draw.line([p(22, 22), p(78, 22)], fill=INK, width=max(3, int(scale * 1.3)))
    # The drape: back panel (lighter) and front panel falling to a slanted hem.
    sheer = Image.new("RGBA", image.size, (0, 0, 0, 0))
    sd = ImageDraw.Draw(sheer)
    back = _mix(rgb, (255, 255, 255), 0.35)
    sd.polygon([p(24, 22), p(76, 22), p(78, 80), p(22, 80)], fill=(*back, 235))
    sd.polygon([p(24, 22), p(76, 22), p(74, 86.5), p(28, 80.5)], fill=(*rgb, 230))
    # A soft fold running across the front panel.
    sd.polygon([p(40, 22), p(48, 22), p(60, 84.5), p(52, 83.5)], fill=(*_mix(rgb, (255, 255, 255), 0.22), 200))
    image.paste(sheer, mask=sheer)
    # Gold woven border along both hems, then tassels.
    _woven_band(draw, *p(22, 76), *p(78, 80))
    hem = [(28 + i * 5.2, 84 + (90 - 84) * i / 9) for i in range(10)]
    band = Image.new("L", image.size, 0)
    ImageDraw.Draw(band).polygon([p(28, 80.5), p(74, 86.5), p(74, 90), p(28, 84)], fill=255)
    layer = image.copy()
    _woven_band(ImageDraw.Draw(layer), *p(26, 80), *p(76, 90))
    image.paste(layer, mask=band)
    for x, y in hem:
        draw.line([p(x, y), p(x, y + 4.5)], fill=GOLD, width=max(2, int(scale * 0.6)))
        draw.ellipse([*p(x - 0.9, y + 4.2), *p(x + 0.9, y + 6)], fill=GOLD)


def garment(kind: str, colour: str, *, width: int = 800, height: int = 1000) -> bytes:
    """A garment `kind` in `colour` with a gold border, on a pale tint of the colour."""
    rgb = _rgb(colour)
    image = _gradient((width, height), _mix(rgb, (255, 255, 255), 0.9), _mix(rgb, (255, 255, 255), 0.78))
    draw = ImageDraw.Draw(image)
    scale = width * 0.0075
    left = (width - 100 * scale) / 2
    top = (height - 100 * scale) / 2 - height * 0.04
    pts = [(left + x * scale, top + y * scale) for x, y in SHAPES.get(kind, SHAPES["kurta"])]
    if kind != "dupatta":  # the dupatta draws its own sheer layers
        draw.polygon(pts, fill=rgb)
    ys = [p[1] for p in pts]
    xs = [p[0] for p in pts]
    bottom = max(ys)
    band = scale * 4.5
    if kind == "dupatta":
        _dupatta(image, left, top, scale, rgb)
    elif kind in ("saree", "kurta", "frock"):
        # Gold border along the hem, clipped to the garment.
        mask = Image.new("L", image.size, 0)
        ImageDraw.Draw(mask).polygon(pts, fill=255)
        layer = image.copy()
        _woven_band(ImageDraw.Draw(layer), min(xs), bottom - band, max(xs), bottom)
        if kind == "saree":
            # The pallu: a second band running over the shoulder.
            ImageDraw.Draw(layer).line([(left + 60 * scale, top + 8 * scale), (left + 72 * scale, top + 52 * scale)], fill=GOLD, width=int(band * 0.8))
        image.paste(layer, mask=mask)
    elif kind == "mundu":
        for i in range(3):
            y = top + (40 + i * 12.5) * scale
            draw.rectangle([left + 14 * scale, y, left + 86 * scale, y + 10 * scale], fill=_mix(rgb, (255, 255, 255), 0.15 * i))
            _woven_band(draw, left + 14 * scale, y + 7.5 * scale, left + 86 * scale, y + 10 * scale)
    elif kind == "jhumka":
        cx = left + 50 * scale
        draw.arc([cx - 6 * scale, top + 8 * scale, cx + 6 * scale, top + 24 * scale], 180, 360, fill=GOLD, width=int(scale * 1.4))
        draw.polygon(pts, fill=GOLD)
        for i in range(9):
            bx = left + (32 + i * 4.5) * scale
            draw.ellipse([bx - scale * 1.6, top + 63 * scale, bx + scale * 1.6, top + 66.2 * scale], fill=rgb)
    elif kind == "potli":
        draw.rectangle([left + 36 * scale, top + 26 * scale, left + 64 * scale, top + 31 * scale], fill=GOLD)
        _woven_band(draw, left + 26 * scale, top + 66 * scale, left + 74 * scale, top + 71 * scale)
    font = ImageFont.load_default(size=int(width * 0.04))
    label = "SAMPLE"
    box = draw.textbbox((0, 0), label, font=font)
    draw.text(((width - (box[2] - box[0])) / 2, height - height * 0.09), label, fill=INK, font=font)
    return _png(image)


def banner(colour: str, kind: str, *, width: int, height: int) -> bytes:
    """A banner background: deep colour, woven bands, a large garment drawing off to one side.

    The words go on top as HTML (the banner's heading and text), not into the image.
    """
    rgb = _rgb(colour)
    image = _gradient((width, height), _mix(rgb, (0, 0, 0), 0.05), _mix(rgb, (0, 0, 0), 0.35))
    draw = ImageDraw.Draw(image)
    # Soft circles for depth.
    for i, (fx, fy, fr) in enumerate(((0.78, 0.35, 0.42), (0.92, 0.85, 0.3), (0.62, 0.95, 0.22))):
        r = min(width, height) * fr
        draw.ellipse([width * fx - r, height * fy - r, width * fx + r, height * fy + r], fill=_mix(rgb, (255, 255, 255), 0.08 + 0.03 * i))
    band = max(8, height // 60)
    _woven_band(draw, 0, band * 2, width, band * 3)
    _woven_band(draw, 0, height - band * 3, width, height - band * 2)
    # The garment, big, on the right (or centred low on a tall mobile banner).
    piece = Image.open(io.BytesIO(garment(kind, f"#{_mix(rgb, (255, 255, 255), 0.25)[0]:02x}{_mix(rgb, (255, 255, 255), 0.25)[1]:02x}{_mix(rgb, (255, 255, 255), 0.25)[2]:02x}", width=600, height=750))).convert("RGBA")
    # Drop the tinted background: keep only pixels that differ from the corner colour.
    corner = piece.getpixel((5, 5))
    alpha = Image.new("L", piece.size, 0)
    px, ap = piece.load(), alpha.load()
    for y in range(piece.height):
        for x in range(piece.width):
            r, g, b, _ = px[x, y]
            if math.dist((r, g, b), corner[:3]) > 28 and y < piece.height * 0.86:
                ap[x, y] = 255
    piece.putalpha(alpha)
    target_h = int(height * (0.9 if width > height else 0.55))
    piece = piece.resize((int(piece.width * target_h / piece.height), target_h))
    x = int(width * 0.72 - piece.width / 2) if width > height else int((width - piece.width) / 2)
    y = int((height - target_h) / 2) if width > height else int(height * 0.08)
    image.paste(piece, (x, y), piece)
    return _png(image)
