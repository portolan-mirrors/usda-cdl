"""Render the collection's framed 3:2 PNG thumbnail from the newest year's overview.

The frame is the Corn Belt (Iowa, Illinois and their neighbours) at 1024 x 683
px in Web Mercator, over the Esri World Light Gray canvas, from the all-class
RGBA overview with nearest-neighbour resampling. Where the overview's alpha is
0 (Background), the basemap shows. The render fails when less than half of
the frame is coloured, and the previous thumbnail is kept.

    python tools/make_thumbnail.py catalog/cdl-30m/<era>/cdl-<year>/overview.tif
"""
from __future__ import annotations

import math
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np
import rasterio
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "catalog" / "cdl-30m" / "thumbnail.png"
W, H = 1024, 683
R = 6378137.0
FRAME = (-90.5, 41.6, 14.0)      # centre lon, centre lat, width in degrees
BASEMAP = """<GDAL_WMS><Service name="TMS"><ServerUrl>https://services.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Light_Gray_Base/MapServer/tile/${z}/${y}/${x}</ServerUrl></Service>
<DataWindow><UpperLeftX>-20037508.34</UpperLeftX><UpperLeftY>20037508.34</UpperLeftY><LowerRightX>20037508.34</LowerRightX><LowerRightY>-20037508.34</LowerRightY><TileLevel>15</TileLevel><TileCountX>1</TileCountX><TileCountY>1</TileCountY><YOrigin>top</YOrigin></DataWindow>
<Projection>EPSG:3857</Projection><BlockSizeX>256</BlockSizeX><BlockSizeY>256</BlockSizeY><BandsCount>3</BandsCount></GDAL_WMS>"""
MIN_COVER = 0.5


def merc(lon: float, lat: float) -> tuple[float, float]:
    return R * math.radians(lon), R * math.log(math.tan(math.pi / 4 + math.radians(lat) / 2))


def bounds(lon: float, lat: float, width: float) -> list[float]:
    cx, cy = merc(lon, lat)
    half_w = R * math.radians(width) / 2
    half_h = half_w * H / W
    return [cx - half_w, cy - half_h, cx + half_w, cy + half_h]


def warp(path: str, b: list[float], alg: str, tmp: Path) -> np.ndarray:
    out = tmp / f"{Path(path).stem}-frame.tif"
    subprocess.run(["gdalwarp", "-q", "-overwrite", "-t_srs", "EPSG:3857",
                    "-te", *map(str, b), "-ts", str(W), str(H), "-r", alg,
                    "-dstnodata", "0", path, str(out)], check=True)
    with rasterio.open(out) as ds:
        return ds.read()


def render(overview: Path, out: Path = OUT) -> float:
    b = bounds(*FRAME)
    with tempfile.TemporaryDirectory() as tmpdir:
        tmp = Path(tmpdir)
        wms = tmp / "basemap.xml"
        wms.write_text(BASEMAP)
        base = warp(str(wms), b, "bilinear", tmp).transpose(1, 2, 0).astype(np.float32)
        rgba = warp(str(overview), b, "near", tmp).transpose(1, 2, 0).astype(np.float32)
    alpha = rgba[..., 3:4] / 255
    img = base * (1 - alpha) + rgba[..., :3] * alpha
    cover = float((alpha[..., 0] > 0).mean())
    if cover < MIN_COVER:
        raise SystemExit(f"only {cover:.0%} of the frame is coloured; keeping the previous "
                         "thumbnail")
    out.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(img.astype(np.uint8)).save(out, optimize=True)
    print(f"{out.relative_to(ROOT)}: {cover:.0%} coloured")
    return cover


if __name__ == "__main__":
    render(Path(sys.argv[1]))
