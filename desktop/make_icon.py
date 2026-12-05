"""Draws the app icon: the two-rectangle logo from the pages' header (viewBox 0 0 56 56).

    <rect x="6"  y="6"  width="28" height="28" rx="6" fill="#2F4A6D"/>
    <rect x="22" y="22" width="28" height="28" rx="6" fill="none" stroke="#2F4A6D" stroke-width="3"/>

Writes icon.ico (Windows), icon.icns (macOS) and icon.png (a 1024 px preview) next to this file.
Only needed when the logo changes; the build uses the saved files. Needs Pillow:

    python -m pip install pillow
    python desktop/make_icon.py
"""
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw

HERE = Path(__file__).resolve().parent
PRIMARY = (0x2F, 0x4A, 0x6D)          # --color-primary in the pages
SUPERSAMPLE = 8


def _rounded(size: int, box, radius: float) -> Image.Image:
    mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(mask).rounded_rectangle(box, radius=radius, fill=255)
    return mask


def draw(px: int) -> Image.Image:
    """The logo at px x px, transparent background."""
    big = px * SUPERSAMPLE
    k = big / 56.0
    # At 16 px the 3-unit outline would be under 1 px and wash out; keep it at least 1.25 px.
    stroke = max(3.0, 1.25 * 56.0 / px)
    half = stroke / 2

    def box(x0, y0, x1, y1):
        return [x0 * k, y0 * k, x1 * k - 1, y1 * k - 1]

    filled = _rounded(big, box(6, 6, 34, 34), 6 * k)
    # SVG strokes are centred on the outline: half outside, half inside.
    outer = _rounded(big, box(22 - half, 22 - half, 50 + half, 50 + half), (6 + half) * k)
    inner = _rounded(big, box(22 + half, 22 + half, 50 - half, 50 - half), max(6 - half, 0) * k)
    ring = ImageChops.subtract(outer, inner)
    mask = ImageChops.lighter(filled, ring).resize((px, px), Image.LANCZOS)

    img = Image.new("RGBA", (px, px), PRIMARY + (0,))
    img.putalpha(mask)
    return img


def main() -> None:
    ico_sizes = [16, 20, 24, 32, 40, 48, 64, 96, 128, 256]
    images = [draw(s) for s in ico_sizes]
    images[-1].save(HERE / "icon.ico", format="ICO", sizes=[(s, s) for s in ico_sizes],
                    append_images=images[:-1])

    icns_sizes = [16, 32, 64, 128, 256, 512, 1024]
    icns = [draw(s) for s in icns_sizes]
    icns[-1].save(HERE / "icon.icns", format="ICNS", append_images=icns[:-1])

    icns[-1].save(HERE / "icon.png")
    print("Wrote icon.ico, icon.icns, icon.png in", HERE)


if __name__ == "__main__":
    main()
