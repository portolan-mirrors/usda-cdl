"""Unit tests of the conversion checks, on tiny synthetic rasters. No network.

    python tests/test_convert.py
"""
from __future__ import annotations

import shutil
import sys
import tempfile
import zipfile
from pathlib import Path

import numpy as np
import rasterio
from rasterio.transform import from_origin

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import convert  # noqa: E402
import make_overview  # noqa: E402

FAILURES: list[str] = []


def check(ok: bool, what: str) -> None:
    if not ok:
        FAILURES.append(what)


def write(path: Path, data: np.ndarray, crs="EPSG:5070", res=30.0) -> Path:
    with rasterio.open(path, "w", driver="GTiff", width=data.shape[1], height=data.shape[0],
                       count=1, dtype=data.dtype, crs=crs,
                       transform=from_origin(-2356095, 3172605, res, res)) as dst:
        dst.write(data, 1)
    return path


def raises(fn, *args) -> bool:
    try:
        fn(*args)
    except SystemExit:
        return True
    return False


def test_compare(tmp: Path) -> None:
    data = (np.arange(600 * 300) % 7).astype(np.uint8).reshape(600, 300)
    a = write(tmp / "a.tif", data)
    b = write(tmp / "b.tif", data.copy())
    counts = convert.compare(a, b, 2)
    check(counts.tolist() == np.bincount(data.ravel(), minlength=256).tolist(),
          "compare returns the per-value counts of identical rasters")
    changed = data.copy()
    changed[599, 299] ^= 1
    c = write(tmp / "c.tif", changed)
    check(raises(convert.compare, a, c, 2), "compare stops on one differing pixel")


def test_check_statistics(tmp: Path) -> None:
    data = np.ones((64, 64), np.uint8)
    bare = write(tmp / "bare.tif", data)
    check(raises(convert.check_statistics, bare), "check_statistics rejects a file without them")
    with rasterio.open(bare, "r+") as dst:
        dst.update_tags(1, **{t: "1" for t in convert.STAT_TAGS})
    check(not raises(convert.check_statistics, bare), "check_statistics accepts embedded tags")


def test_translate_statistics(tmp: Path) -> None:
    """translate() recomputes statistics with nodata 0 even when the source
    carries a partial set in a sidecar, as NASS's .aux does."""
    if not shutil.which("gdal_translate"):
        print("skip translate test: no gdal_translate")
        return
    data = np.zeros((512, 512), np.uint8)
    data[:128, :] = 5  # a quarter of the pixels are data
    src = write(tmp / "nass.tif", data)
    Path(str(src) + ".aux.xml").write_text(
        '<PAMDataset><PAMRasterBand band="1"><Metadata>'
        '<MDI key="STATISTICS_MAXIMUM">5</MDI><MDI key="STATISTICS_MEAN">1</MDI>'
        '<MDI key="STATISTICS_MINIMUM">0</MDI><MDI key="STATISTICS_STDDEV">2</MDI>'
        '</Metadata></PAMRasterBand></PAMDataset>')
    out = tmp / "out" / "cog.tif"
    convert.translate(src, out, 1)
    check(not raises(convert.check_statistics, out), "translate embeds every statistic")
    with rasterio.Env(GDAL_PAM_ENABLED="NO"), rasterio.open(out) as dst:
        tags = dst.tags(1)
    check(abs(float(tags.get("STATISTICS_VALID_PERCENT", -1)) - 25) < 0.01,
          f"valid percent counts nodata 0 out, got {tags.get('STATISTICS_VALID_PERCENT')}")
    check(tags.get("STATISTICS_MINIMUM") == "5", "statistics recomputed, not copied")
    # NASS's whole table (Histogram included) ends up in the sidecar.
    rat_src = write(tmp / "rat.tif", data)
    Path(str(rat_src) + ".aux.xml").write_text(
        '<PAMDataset><PAMRasterBand band="1"><GDALRasterAttributeTable Row0Min="0" '
        'BinSize="1" tableType="thematic">'
        '<FieldDefn index="0"><Name>Histogram</Name><Type>1</Type><Usage>1</Usage></FieldDefn>'
        '<FieldDefn index="1"><Name>Class_Names</Name><Type>2</Type><Usage>2</Usage></FieldDefn>'
        + "".join(f'<Row index="{i}"><F>{c}</F><F>{n}</F></Row>' for i, (c, n) in
                  enumerate([(196608, "Background"), (0, ""), (0, ""), (0, ""), (0, ""),
                             (65536, "Soybeans")]))
        + '</GDALRasterAttributeTable></PAMRasterBand></PAMDataset>')
    rat = convert.gdalinfo(rat_src)["rat"]
    rat_out = tmp / "out" / "rat_cog.tif"
    convert.translate(rat_src, rat_out, 1)
    convert.write_sidecar(rat_out, rat)
    check(not raises(convert.check_sidecar, rat_out, rat), "the sidecar has NASS's columns")
    got = convert.gdalinfo(rat_out)["rat"]
    check([f["name"] for f in got["fieldDefn"]] == ["Histogram", "Class_Names"]
          and got["row"][5]["f"] == [65536.0, "Soybeans"], f"sidecar table, got {got['row'][5:6]}")
    # A stale sidecar with a table must not survive a conversion whose
    # source has none.
    side = Path(str(out) + ".aux.xml")
    side.write_text("<PAMDataset><GDALRasterAttributeTable/></PAMDataset>")
    plain = write(tmp / "plain.tif", data)
    convert.translate(plain, out, 1)
    check(raises(convert.check_sidecar, out), "a stale sidecar is removed, so the check fails")


def test_check_grid(tmp: Path) -> None:
    data = np.zeros((4, 4), np.uint8)
    with rasterio.open(write(tmp / "ok.tif", data)) as src:
        check(not raises(convert.check_grid, src), "check_grid accepts EPSG:5070 at 30 m")
    with rasterio.open(write(tmp / "wgs.tif", data, crs="EPSG:4326", res=0.001)) as src:
        check(raises(convert.check_grid, src), "check_grid rejects EPSG:4326")
    with rasterio.open(write(tmp / "utm.tif", data, crs="EPSG:26915")) as src:
        check(raises(convert.check_grid, src), "check_grid rejects NAD83 UTM")
    with rasterio.open(write(tmp / "r10.tif", data, res=10.0)) as src:
        check(raises(convert.check_grid, src), "check_grid rejects a 10 m grid")
    with rasterio.open(write(tmp / "u16.tif", data.astype(np.uint16))) as src:
        check(raises(convert.check_grid, src), "check_grid rejects uint16")


def info(fields: list[str], rows: list[list]) -> dict:
    entries = [[0, 0, 0, 0]] * 256
    entries = [list(e) for e in entries]
    entries[1] = [255, 211, 0, 255]
    entries[5] = [38, 112, 0, 255]
    return {"bands": [{"colorTable": {"entries": entries}}],
            "rat": {"fieldDefn": [{"name": f} for f in fields],
                    "row": [{"index": i, "f": r} for i, r in enumerate(rows)]}}


def test_classes_from() -> None:
    want = [{"value": 1, "name": "Corn", "rgb": "FFD300"},
            {"value": 5, "name": "Soybeans", "rgb": "267000"}]
    rows = [[0, ""], [9, "Corn"], [0, ""], [0, ""], [0, ""], [4, "Soybeans"]]
    check(convert.classes_from(info(["Histogram", "Class_Names"], rows)) == want,
          "classes_from reads Class_Names after Histogram")
    swapped = [[r[1], 255, r[0]] for r in rows]
    check(convert.classes_from(info(["Class_Names", "Opacity", "Histogram"], swapped)) == want,
          "classes_from reads Class_Names first")
    check(raises(convert.classes_from, info(["Histogram", "Value"], rows)),
          "classes_from refuses a table without Class_Names")


def test_extract_crc(tmp: Path) -> None:
    zpath = tmp / "2030_30m_cdls.zip"
    for body in (b"first release", b"fixed release"):  # same length, other bytes
        with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("2030_30m_cdls.tif", b"tif")
            z.writestr("2030_30m_cdls.aux", body)
        convert.extract(2030, zpath, tmp / "src")
    check((tmp / "src" / "2030_30m_cdls.aux").read_bytes() == b"fixed release",
          "extract replaces a member of the same size from an earlier zip")


def test_has_histogram() -> None:
    def rat(*names):
        return {"fieldDefn": [{"name": n} for n in names]}
    check(not convert.has_histogram(rat("Class_Names", "Opacity")),
          "a table without Histogram is refused")
    check(convert.has_histogram(rat("Histogram", "Class_Names")), "Histogram first is accepted")
    check(convert.has_histogram(rat("Class_Names", "Opacity", "Histogram")),
          "Histogram last is accepted")
    check(not convert.has_histogram(None), "no table is refused")


def test_overview_helpers() -> None:
    lut = make_overview.lut_for({0: (1, 2, 3, 255), 1: (255, 211, 0, 255),
                                 195: (9, 9, 9, 255), 111: (7, 7, 7, 255)},
                                make_overview.CROP_RANGES)
    check(lut[0].tolist() == [0, 0, 0, 0], "lut_for leaves Background transparent")
    check(lut[1].tolist() == [255, 211, 0, 255], "lut_for keeps a crop")
    check(lut[195][3] == 0 and lut[111][3] == 0, "the crops lut drops wetlands and water")
    grid = np.zeros((10, 10), np.uint8)
    grid[3:5, 6:8] = 1
    t = rasterio.Affine(1000, 0, 0, 0, -1000, 0)
    west, south, east, north = make_overview.footprint(grid, t)
    check(west > 0 and east > west and north < 0 and south < north,
          "footprint pads the data box by one pixel, in lon/lat")
    check(abs((east - west) - 4 * 1000 * 180 / 20037508.34) < 1e-3,
          "footprint spans the data plus one pixel each side")


def main() -> int:
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        test_compare(tmp)
        test_check_grid(tmp)
        test_check_statistics(tmp)
        test_translate_statistics(tmp)
        test_extract_crc(tmp)
    test_classes_from()
    test_overview_helpers()
    test_has_histogram()
    for f in FAILURES:
        print(f"FAIL: {f}")
    if FAILURES:
        return 1
    print("OK: conversion checks hold")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
