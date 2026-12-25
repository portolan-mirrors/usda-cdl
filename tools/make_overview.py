"""Build a year's web overview COGs from its 30 m COG, and record them in the state.

The COG is read through its own mode-resampled internal overviews and warped
with ``mode`` resampling to Web Mercator at zoom 8 (about 611 m a pixel at
the equator, about 470 m over Iowa), the projection maplibre-cog-protocol
needs. The class grid is then written twice as an 8-bit RGBA DEFLATE COG:

* ``overview.tif``: every class in NASS's colours, alpha 0 for Background;
* ``overview-crops.tif``: only the codes NASS's data dictionary files under
  "CROPS" (1-60, 66-80 and 195-255), in NASS's colours; everything else
  transparent, so a basemap shows through.

Both are pictures for maps, not data: their pixels are colours. Each gets its
band statistics embedded (as GDAL computes them over the opaque pixels), so a
viewer's default stretch shows NASS's colours. The data footprint (the lon/lat
box of the non-Background pixels, padded by one overview pixel) becomes the
item's bbox.

    python tools/make_overview.py 2023 --cogs work/cogs
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np
import rasterio
from rasterio.enums import ColorInterp
from rasterio.warp import transform_bounds

sys.path.insert(0, str(Path(__file__).resolve().parent))
from convert import STATE, digests  # noqa: E402

RES = 156543.03392804097 / 2 ** 8      # Web Mercator zoom 8, metres a pixel
# NASS's data dictionary groups the codes: "CROPS 1-60", "NON-CROP 61-65",
# "CROPS 66-80", "OTHER 81-109", "NLCD-DERIVED CLASSES 110-195" and
# "CROPS 195-255" (195 itself is Herbaceous Wetlands, an NLCD class).
CROP_RANGES = ((1, 60), (66, 80), (196, 255))
VARIANTS = {"overview": None, "overview-crops": CROP_RANGES}


def is_crop(value: int) -> bool:
    return any(lo <= value <= hi for lo, hi in CROP_RANGES)


def lut_for(colormap: dict, ranges) -> np.ndarray:
    lut = np.zeros((256, 4), np.uint8)
    for code, rgba in colormap.items():
        if code == 0 or (ranges and not any(lo <= code <= hi for lo, hi in ranges)):
            continue
        lut[code] = (*rgba[:3], 255)
    return lut


def rgba_statistics(counts: np.ndarray, lut: np.ndarray) -> list[dict]:
    """GDAL STATISTICS_* of each RGBA band from the class histogram: colour
    bands over the opaque pixels (as GDAL does with an alpha mask), alpha
    over all of them."""
    counts = counts.astype(np.float64)
    opaque = np.where(lut[:, 3] > 0, counts, 0)
    out = []
    for band in range(4):
        weights = counts if band == 3 else opaque
        values = lut[:, band].astype(np.float64)
        n = weights.sum()
        present = weights > 0
        mean = float((weights * values).sum() / n) if n else 0.0
        std = float(np.sqrt((weights * (values - mean) ** 2).sum() / n)) if n else 0.0
        out.append({
            "STATISTICS_MINIMUM": f"{values[present].min():g}" if n else "0",
            "STATISTICS_MAXIMUM": f"{values[present].max():g}" if n else "0",
            "STATISTICS_MEAN": f"{mean:.6f}",
            "STATISTICS_STDDEV": f"{std:.6f}",
            "STATISTICS_VALID_PERCENT": f"{100 * n / counts.sum():.4f}",
        })
    return out


def warp(cog: Path, tmp: Path) -> tuple[np.ndarray, dict, dict]:
    out = tmp / "grid.tif"
    subprocess.run(["gdalwarp", "-q", "-overwrite", "-t_srs", "EPSG:3857",
                    "-tr", repr(RES), repr(RES), "-tap", "-r", "mode",
                    "-srcnodata", "0", "-dstnodata", "0", "-co", "COMPRESS=DEFLATE",
                    "-multi", "-wo", "NUM_THREADS=ALL_CPUS", str(cog), str(out)], check=True)
    with rasterio.open(out) as ds:
        return ds.read(1), ds.profile, ds.colormap(1)


def write(grid: np.ndarray, profile: dict, lut: np.ndarray, out: Path, tags: dict) -> None:
    rgba = np.moveaxis(lut[grid], -1, 0)
    prof = {
        "driver": "COG", "width": grid.shape[1], "height": grid.shape[0], "count": 4,
        "dtype": "uint8", "crs": "EPSG:3857", "transform": profile["transform"],
        "compress": "DEFLATE", "level": 9, "blocksize": 512, "photometric": "RGB",
        "overview_resampling": "nearest", "bigtiff": "NO",
    }
    out.parent.mkdir(parents=True, exist_ok=True)
    with rasterio.open(out, "w", **prof) as dst:
        dst.colorinterp = [ColorInterp.red, ColorInterp.green, ColorInterp.blue,
                           ColorInterp.alpha]
        dst.write(rgba)
        dst.update_tags(**tags)
        counts = np.bincount(grid.ravel(), minlength=256)
        for band, stats in enumerate(rgba_statistics(counts, lut), start=1):
            dst.update_tags(band, **stats)


def footprint(grid: np.ndarray, transform) -> list[float]:
    rows = np.flatnonzero(grid.any(axis=1))
    cols = np.flatnonzero(grid.any(axis=0))
    r0, r1 = max(rows[0] - 1, 0), min(rows[-1] + 2, grid.shape[0])
    c0, c1 = max(cols[0] - 1, 0), min(cols[-1] + 2, grid.shape[1])
    west, north = transform * (c0, r0)
    east, south = transform * (c1, r1)
    return [round(v, 4) for v in transform_bounds("EPSG:3857", "EPSG:4326",
                                                  west, south, east, north)]


def build(year: int, cogs: Path) -> dict:
    path = STATE / f"cdl-{year}.json"
    state = json.loads(path.read_text())
    ydir = cogs / str(year)
    cog = ydir / state["cog"]["name"]
    with tempfile.TemporaryDirectory(dir=ydir) as tmpdir:
        grid, profile, colormap = warp(cog, Path(tmpdir))
    t = profile["transform"]
    tags = {"source": state["source"]["url"], "year": str(year),
            "resampling": "mode, from the 30 m COG's mode overviews, to Web Mercator zoom 8"}
    state["overviews"] = {}
    for name, ranges in VARIANTS.items():
        out = ydir / f"{name}.tif"
        write(grid, profile, lut_for(colormap, ranges), out, tags)
        state["overviews"][name] = {"name": out.name, **digests(out),
                                    "shape": list(grid.shape),
                                    "transform": [t.a, t.b, t.c, t.d, t.e, t.f]}
    state["footprint"] = footprint(grid, t)
    path.write_text(json.dumps(state, indent=1) + "\n")
    print(f"{year}: overviews {grid.shape[1]} x {grid.shape[0]}, footprint {state['footprint']}")
    return state


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("years", nargs="+", type=int)
    ap.add_argument("--cogs", type=Path, required=True)
    args = ap.parse_args()
    for year in args.years:
        build(year, args.cogs)
    return 0


if __name__ == "__main__":
    sys.exit(main())
