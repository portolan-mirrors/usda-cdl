"""Draw the catalog icon: a 2 x 2 grid of NASS's colours for its four biggest
field crops (corn, soybeans, winter wheat, cotton), like four fields seen from
above. It is not a USDA or NASS logo, which this mirror does not use.

    python tools/icon.py      # writes catalog/_assets/icon.png
"""
from pathlib import Path

from PIL import Image, ImageDraw

OUT = Path(__file__).resolve().parent.parent / "catalog" / "_assets" / "icon.png"
# NASS colour table entries: 1 Corn, 5 Soybeans, 24 Winter Wheat, 2 Cotton.
COLOURS = ["#FFD300", "#267000", "#A57000", "#FF2626"]
SIZE, GAP = 256, 12


def main() -> None:
    img = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    half = (SIZE - 3 * GAP) // 2
    for i, colour in enumerate(COLOURS):
        x = GAP + (i % 2) * (half + GAP)
        y = GAP + (i // 2) * (half + GAP)
        draw.rounded_rectangle([x, y, x + half, y + half], radius=18, fill=colour)
    img.save(OUT, optimize=True)
    print(f"wrote {OUT}")


if __name__ == "__main__":
    main()
