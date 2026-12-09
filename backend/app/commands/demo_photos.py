"""The demo store's photographs (app/commands/demo_media), and pictures made from them.

The photos and the hero video were supplied for the demo store and are cleared
for that use. Banners and the lookbook cover are composed here from those photos: a
row of panels, each cropped to the part of the photo named in CROPS, so a
portrait shot fills a wide banner without cutting through the garment.
"""

from __future__ import annotations

import io
from pathlib import Path

from PIL import Image, ImageOps

MEDIA = Path(__file__).with_name("demo_media")

# photo -> the box worth showing in a panel: (left, top, right, bottom) as fractions.
CROPS: dict[str, tuple[float, float, float, float]] = {
    "dress-1-a.jpg": (0.0, 0.0, 1.0, 0.85),
    "dress-1-b.jpg": (0.0, 0.0, 1.0, 0.85),
    "shirt-1-a.jpg": (0.0, 0.0, 1.0, 0.7),
    "shirt-1-b.jpg": (0.0, 0.0, 1.0, 0.75),
    "shirt-1-c.jpg": (0.0, 0.05, 1.0, 0.7),
    "shirt-2-a.jpg": (0.0, 0.0, 1.0, 0.85),
    "shirt-2-c.jpg": (0.0, 0.0, 0.56, 0.9),  # the model; the flat shot is on the right
    "top-1-a.jpg": (0.0, 0.0, 1.0, 0.8),
    "top-1-c.jpg": (0.0, 0.0, 1.0, 1.0),
}


def read(name: str) -> bytes:
    return (MEDIA / name).read_bytes()


def _photo(name: str) -> Image.Image:
    image = ImageOps.exif_transpose(Image.open(MEDIA / name)).convert("RGB")
    left, top, right, bottom = CROPS.get(name, (0.0, 0.0, 1.0, 1.0))
    w, h = image.size
    return image.crop((round(left * w), round(top * h), round(right * w), round(bottom * h)))


def _jpeg(image: Image.Image) -> bytes:
    out = io.BytesIO()
    image.save(out, "JPEG", quality=84, optimize=True, progressive=True)
    return out.getvalue()


def panels(names: list[str], *, width: int, height: int) -> bytes:
    """The photos side by side in equal panels, each filled (cropped to fit, top kept)."""
    sheet = Image.new("RGB", (width, height), "white")
    x = 0
    for i, name in enumerate(names):
        panel_width = (width - x) // (len(names) - i)
        size = (panel_width, height)
        panel = ImageOps.fit(_photo(name), size, Image.LANCZOS, centering=(0.5, 0.0))
        sheet.paste(panel, (x, 0))
        x += panel_width
    return _jpeg(sheet)
