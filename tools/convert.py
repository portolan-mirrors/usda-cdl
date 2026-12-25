"""Convert one year's national 30 m CDL from NASS's zip into a COG, and record it.

Steps, for one year:

1. Download ``<year>_30m_cdls.zip`` from NASS (skipped when a local copy has
   the size NASS's HEAD reports).
2. Extract the GeoTIFF, its ERDAS ``.aux`` (which holds NASS's raster
   attribute table: the class names) and NASS's metadata documents. The
   ``.tif.ovr`` pyramids are not extracted: the COG builds its own.
3. Check the CRS is NAD83 / Conus Albers (EPSG:5070) and the grid is 30 m.
4. Write the COG with ``gdal_translate -of COG``: DEFLATE, 512 px blocks,
   mode-resampled internal overviews, nodata 0 (NASS's "Background"), the CRS
   tagged as EPSG:5070, the colour table kept, and band statistics (min,
   max, mean, stddev, valid percent) recomputed with ``-stats`` and
   embedded, which Portolan requires; for class codes only the valid percent
   means much. GDAL then leaves a ``.tif.aux.xml`` sidecar whose attribute
   table has only the name columns, so convert.py replaces that table with
   NASS's whole one (every column and row, read with gdalinfo from the source
   GeoTIFF) and checks it by reading it back through GDAL. The sidecar is
   published next to the COG.
5. Compare every pixel of the COG with the source, block by block, and count
   the pixels of each class on the way. Any difference stops the run.
6. Hash the outputs and write ``state/cdl-<year>.json``, which is all that
   tools/build_catalog.py needs to describe the year.

    python tools/convert.py 2023 --work /scratch/usda-cdl --out work/cogs

Peak disk use is the zip, the extracted GeoTIFF and the COG (about 7.5 GB for
a year); see the README's sync section for the measurements.
"""
from __future__ import annotations

import argparse
import hashlib
import http.client
import json
import os
import shutil
import subprocess
import sys
import time
import xml.etree.ElementTree as ET
import zipfile
import zlib
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import rasterio
from rasterio.crs import CRS
from rasterio.windows import Window

sys.path.insert(0, str(Path(__file__).resolve().parent))
import upstream  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
STATE = ROOT / "state"
EPSG = 5070
NODATA = 0
# Members of the zip that are documentation, copied as they are.
DOC_SUFFIXES = (".htm", ".html", ".xml", ".txt")
COG_OPTIONS = ["COMPRESS=DEFLATE", "LEVEL=6", "BLOCKSIZE=512", "BIGTIFF=IF_SAFER",
               "OVERVIEWS=IGNORE_EXISTING", "OVERVIEW_RESAMPLING=MODE",
               "STATISTICS=YES"]


def now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def digests(path: Path) -> dict:
    sha, md5 = hashlib.sha256(), hashlib.md5()  # noqa: S324 - ETag check, not security
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 22), b""):
            sha.update(chunk)
            md5.update(chunk)
    return {"size": path.stat().st_size, "sha256": sha.hexdigest(), "md5": md5.hexdigest()}


def download(year: int, url: str, size: int, dest: Path, attempts: int = 4) -> Path:
    """NASS's zip, at the announced size. The whole transfer is retried: NASS's
    server drops connections and answers 500 under load."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists() and dest.stat().st_size == size:
        print(f"{year}: zip already here ({size:,} bytes)", flush=True)
        return dest
    part = dest.with_suffix(".part")
    for attempt in range(1, attempts + 1):
        t0 = time.time()
        try:
            with upstream.request(url) as resp, part.open("wb") as out:
                shutil.copyfileobj(resp, out, 1 << 22)
            got = part.stat().st_size
            if got != size:
                raise OSError(f"downloaded {got:,} bytes, NASS announced {size:,}")
        except (OSError, http.client.HTTPException) as exc:  # resets, timeouts, short reads
            part.unlink(missing_ok=True)
            if attempt == attempts:
                raise SystemExit(f"{year}: download failed {attempts} times: {exc}") from None
            wait = 60 * attempt
            print(f"{year}: attempt {attempt} failed ({exc}); retrying in {wait} s", flush=True)
            time.sleep(wait)
            continue
        part.rename(dest)
        print(f"{year}: downloaded {size:,} bytes in {time.time() - t0:.0f} s", flush=True)
        return dest
    raise AssertionError("unreachable")


def crc32(path: Path) -> int:
    crc = 0
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 22), b""):
            crc = zlib.crc32(chunk, crc)
    return crc


def extract(year: int, zpath: Path, dest: Path) -> tuple[Path, list[Path]]:
    """The GeoTIFF (with its .aux) and NASS's documents, extracted to dest."""
    dest.mkdir(parents=True, exist_ok=True)
    tif_name = f"{year}_30m_cdls.tif"
    docs = []
    with zipfile.ZipFile(zpath) as z:
        names = z.namelist()
        if tif_name not in names:
            raise SystemExit(f"{zpath.name} has no {tif_name}: {names}")
        for name in names:
            base = Path(name).name
            keep_raster = base in (tif_name, f"{year}_30m_cdls.aux")
            # The ESRI .tif.xml is an ArcGIS lineage stub, not metadata.
            keep_doc = base.lower().endswith(DOC_SUFFIXES) and not base.endswith(".tif.xml")
            if not (keep_raster or keep_doc) or name.endswith("/"):
                continue
            target = dest / base
            info = z.getinfo(name)
            # Reuse an earlier extraction only if it is this zip's member,
            # byte for byte as far as the zip's CRC-32 can tell.
            if not (target.exists() and target.stat().st_size == info.file_size
                    and crc32(target) == info.CRC):
                with z.open(name) as src, target.open("wb") as out:
                    shutil.copyfileobj(src, out, 1 << 22)
            if keep_doc:
                docs.append(target)
    return dest / tif_name, sorted(docs)


def gdalinfo(path: Path) -> dict:
    out = subprocess.run(["gdalinfo", "-json", str(path)], check=True,
                         capture_output=True, text=True).stdout
    return json.loads(out)


def classes_from(info: dict) -> list[dict]:
    """NASS's classes: every attribute-table row with a name, its colour from
    the embedded colour table. The table's column order differs between years
    (Class_Names first in 2024 on, Histogram first before), so look it up."""
    band = info["bands"][0]
    rat = info.get("rat")
    if not rat:
        raise SystemExit("the GeoTIFF has no raster attribute table (class names)")
    fields = [f["name"].lower() for f in rat["fieldDefn"]]
    try:
        name_at = fields.index("class_names")
    except ValueError:
        raise SystemExit(f"no Class_Names column in the attribute table: {fields}") from None
    colours = band["colorTable"]["entries"]
    out = []
    for row in rat["row"]:
        value = int(row["index"])
        name = str(row["f"][name_at]).strip()
        if not name:
            continue
        r, g, b = colours[value][:3]
        out.append({"value": value, "name": name, "rgb": f"{r:02X}{g:02X}{b:02X}"})
    return out


def check_grid(src) -> None:
    """NAD83 / Conus Albers, 30 m, north up, one uint8 band. NASS writes the
    CRS without an EPSG code in some years, so compare the projection's
    parameters rather than its name; the COG is then tagged EPSG:5070."""
    want = CRS.from_epsg(EPSG).to_dict()
    got = src.crs.to_dict()
    if got.get("proj") != want["proj"] or got.get("datum", got.get("ellps")) not in (
            "NAD83", "GRS80"):
        raise SystemExit(f"CRS is not NAD83 Albers: {got}")
    for key in ("lat_0", "lon_0", "lat_1", "lat_2", "x_0", "y_0"):
        if abs(float(got.get(key, 0)) - float(want.get(key, 0))) > 1e-9:
            raise SystemExit(f"CRS parameter {key} is {got.get(key)}, "
                             f"EPSG:{EPSG} has {want.get(key)}")
    t = src.transform
    if (t.a, t.e, t.b, t.d) != (30.0, -30.0, 0.0, 0.0):
        raise SystemExit(f"not a north-up 30 m grid: {t}")
    if src.count != 1 or src.dtypes[0] != "uint8":
        raise SystemExit(f"expected one uint8 band, got {src.count} x {src.dtypes}")


def translate(src: Path, out: Path, threads: int) -> None:
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_name(out.name + ".tmp.tif")
    # The output's old sidecar goes too, so only this run's can follow it.
    for stale in (tmp, Path(str(tmp) + ".aux.xml"), Path(str(out) + ".aux.xml")):
        stale.unlink(missing_ok=True)
    # -stats recomputes the statistics with nodata 0. Without it the COG
    # driver copies NASS's partial set from the .aux (no valid percent, and
    # computed with Background counted as data).
    cmd = ["gdal_translate", "-q", "-of", "COG", "-a_srs", f"EPSG:{EPSG}",
           "-a_nodata", str(NODATA), "-stats"]
    for opt in COG_OPTIONS + [f"NUM_THREADS={threads}"]:
        cmd += ["-co", opt]
    t0 = time.time()
    subprocess.run(cmd + [str(src), str(tmp)], check=True,
                   env=dict(os.environ, GDAL_PAM_ENABLED="YES", GDAL_CACHEMAX="1024"))
    tmp.rename(out)
    aux = Path(str(tmp) + ".aux.xml")
    if aux.exists():
        aux.rename(Path(str(out) + ".aux.xml"))
    print(f"  COG written in {time.time() - t0:.0f} s", flush=True)


STAT_TAGS = ("STATISTICS_MINIMUM", "STATISTICS_MAXIMUM", "STATISTICS_MEAN",
             "STATISTICS_STDDEV", "STATISTICS_VALID_PERCENT")


def check_statistics(cog: Path) -> None:
    """The band statistics must be in the COG itself, not only in the sidecar."""
    with rasterio.Env(GDAL_PAM_ENABLED="NO"), rasterio.open(cog) as dst:
        tags = dst.tags(1)
    missing = [t for t in STAT_TAGS if t not in tags]
    if missing:
        raise SystemExit(f"{cog.name} lacks embedded {', '.join(missing)}")


def rat_xml(rat: dict) -> ET.Element:
    """A GDALRasterAttributeTable element holding gdalinfo -json's table as it is."""
    el = ET.Element("GDALRasterAttributeTable", {
        "Row0Min": f"{rat.get('row0Min', 0):g}", "BinSize": f"{rat.get('binSize', 1):g}",
        "tableType": rat.get("tableType", "thematic")})
    for f in rat["fieldDefn"]:
        fd = ET.SubElement(el, "FieldDefn", {"index": str(f["index"])})
        ET.SubElement(fd, "Name").text = f["name"]
        ET.SubElement(fd, "Type").text = str(f["type"])
        ET.SubElement(fd, "Usage").text = str(f["usage"])
    for row in rat["row"]:
        r = ET.SubElement(el, "Row", {"index": str(row["index"])})
        for v in row["f"]:
            ET.SubElement(r, "F").text = (f"{v:.0f}" if isinstance(v, float) and v.is_integer()
                                          else str(v))
    return el


def write_sidecar(cog: Path, rat: dict) -> None:
    """Put NASS's whole attribute table in the COG's .aux.xml. gdal_translate
    with -stats keeps only the name columns (it drops the Histogram), so the
    table GDAL wrote is replaced by the source's, every column and row as
    NASS wrote them. The rest of the sidecar is kept."""
    sidecar = Path(str(cog) + ".aux.xml")
    root = ET.parse(sidecar).getroot() if sidecar.exists() else ET.Element("PAMDataset")
    band = root.find("PAMRasterBand[@band='1']")
    if band is None:
        band = ET.SubElement(root, "PAMRasterBand", {"band": "1"})
    for old in band.findall("GDALRasterAttributeTable"):
        band.remove(old)
    band.append(rat_xml(rat))
    ET.indent(root)
    sidecar.write_text(ET.tostring(root, encoding="unicode") + "\n")


def has_histogram(rat: dict | None) -> bool:
    """Whether an attribute table still has NASS's Histogram column."""
    return bool(rat) and any(f["name"].lower() == "histogram" for f in rat.get("fieldDefn", []))


def check_sidecar(cog: Path, rat: dict | None = None) -> None:
    """GDAL must read NASS's attribute table, with all its columns, from the
    COG's sidecar."""
    sidecar = Path(str(cog) + ".aux.xml")
    if not (sidecar.exists() and "GDALRasterAttributeTable" in sidecar.read_text()):
        raise SystemExit(f"{cog.name}: no attribute-table sidecar")
    if rat is not None:
        got = gdalinfo(cog).get("rat") or {}
        want = [f["name"] for f in rat["fieldDefn"]]
        names = [f["name"] for f in got.get("fieldDefn", [])]
        if names != want or len(got.get("row", [])) != len(rat["row"]):
            raise SystemExit(f"{cog.name}: the sidecar table has {names} and "
                             f"{len(got.get('row', []))} rows, NASS's {want} and "
                             f"{len(rat['row'])}")


def compare(src_path: Path, cog_path: Path, threads: int) -> np.ndarray:
    """Pixel counts per class value, after checking every pixel is equal."""
    with rasterio.open(src_path) as src:
        height, width = src.height, src.width
    # 256 rows: each worker holds two strips and bincount's int64 copy of
    # one, about 0.4 GB on the widest grid. At most 8 workers read at once,
    # so the check stays near 3 GB however many threads the COG writer used.
    rows = 256
    bands = [(r, min(rows, height - r)) for r in range(0, height, rows)]

    def one(band):
        r, h = band
        win = Window(0, r, width, h)
        with rasterio.Env(GDAL_CACHEMAX=64), rasterio.open(src_path) as a, \
                rasterio.open(cog_path) as b:
            x, y = a.read(1, window=win), b.read(1, window=win)
        if not np.array_equal(x, y):
            bad = int((x != y).sum())
            raise SystemExit(f"{bad:,} pixels differ in rows {r}..{r + h}")
        return np.bincount(y.ravel(), minlength=256)

    t0 = time.time()
    with ThreadPoolExecutor(min(threads, 8)) as pool:
        counts = sum(pool.map(one, bands))
    print(f"  every pixel equal ({height:,} x {width:,}), {time.time() - t0:.0f} s", flush=True)
    return counts


def convert(year: int, work: Path, out_dir: Path, threads: int, keep: bool) -> dict:
    links = upstream.zip_links(upstream.release_page())
    if year not in links:
        raise SystemExit(f"NASS's release page links no {year} national 30 m zip")
    head = upstream.head(links[year])
    zpath = download(year, head["url"], head["size"], work / "zips" / f"{year}_30m_cdls.zip")
    src_dir = work / "src" / str(year)
    tif, docs = extract(year, zpath, src_dir)
    facts = source_facts(year, zpath)
    if not keep:
        zpath.unlink()
    info = gdalinfo(tif)
    if "rat" not in info:
        raise SystemExit(f"{tif.name}: GDAL ({gdal_version()}) attaches no attribute table "
                         "from NASS's .aux; the COGs are made with GDAL 3.8 (Ubuntu 24.04), "
                         "which does")
    classes = classes_from(info)
    with rasterio.open(tif) as src:
        check_grid(src)
    cog = out_dir / str(year) / f"{year}_30m_cdls.tif"
    translate(tif, cog, threads)
    check_statistics(cog)
    write_sidecar(cog, info["rat"])
    check_sidecar(cog, info["rat"])
    counts = compare(tif, cog, threads)
    named = {c["value"] for c in classes}
    unnamed = [v for v in np.flatnonzero(counts) if v not in named]
    if unnamed:
        raise SystemExit(f"pixels with values NASS's table does not name: {unnamed}")
    for c in classes:
        c["pixels"] = int(counts[c["value"]])
    with rasterio.open(cog) as dst:
        t = dst.transform
        bounds = list(dst.bounds)
        from rasterio.warp import transform_bounds
        wgs84 = [round(v, 6) for v in transform_bounds(dst.crs, "EPSG:4326", *bounds,
                                                       densify_pts=101)]
        overviews = dst.overviews(1)
        shape = [dst.height, dst.width]
    doc_dir = out_dir / str(year) / "metadata"
    doc_dir.mkdir(parents=True, exist_ok=True)
    doc_state = []
    for d in docs:
        shutil.copyfile(d, doc_dir / d.name)
        doc_state.append({"name": d.name, **digests(doc_dir / d.name)})
    aux = Path(str(cog) + ".aux.xml")
    state = {
        "year": year,
        "source": {**head, **facts, "member": tif.name, "member_size": tif.stat().st_size,
                   "checked": now()},
        "cog": {"name": cog.name, **digests(cog), "shape": shape,
                "transform": [t.a, t.b, t.c, t.d, t.e, t.f], "bbox_5070": bounds,
                "bbox": wgs84, "overview_factors": overviews,
                "options": COG_OPTIONS, "gdal": gdal_version()},
        "aux": {"name": aux.name, **digests(aux)} if aux.exists() else None,
        "docs": doc_state,
        "classes": classes,
        "pixels": int(counts.sum()),
        "converted": now(),
    }
    STATE.mkdir(exist_ok=True)
    path = STATE / f"cdl-{year}.json"
    path.write_text(json.dumps(state, indent=1) + "\n")
    if not keep:
        shutil.rmtree(src_dir)
    print(f"{year}: {path.relative_to(ROOT)} written", flush=True)
    return state


FAQ = "https://www.nass.usda.gov/Research_and_Science/Cropland/sarsfaqs2.php"


def release_dates() -> dict[int, str]:
    """Year -> release date, from the FAQ's "The <year> CDL product was
    released <Month D, YYYY>" sentences (NASS states none before 2011)."""
    import html
    import re
    with upstream.request(FAQ) as resp:
        text = html.unescape(re.sub(r"<[^>]+>", " ", resp.read().decode("utf-8", "replace")))
    text = re.sub(r"\s+", " ", text)
    out = {}
    for m in re.finditer(r"The (\d{4}) CDL (?:product )?was released (?:on )?"
                         r"([A-Z][a-z]+ \d{1,2}, \d{4})", text):
        out[int(m.group(1))] = datetime.strptime(m.group(2), "%B %d, %Y").strftime("%Y-%m-%d")
    return out


def source_facts(year: int, zpath: Path) -> dict:
    """The zip's sha256 and NASS's stated release date of the year."""
    z = digests(zpath)
    return {"sha256": z["sha256"], "released": release_dates().get(year)}


def gdal_version() -> str:
    return subprocess.run(["gdal_translate", "--version"], check=True, capture_output=True,
                          text=True).stdout.strip()


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("years", nargs="+", type=int)
    ap.add_argument("--work", type=Path, required=True,
                    help="scratch directory for the zip and the extracted GeoTIFF")
    ap.add_argument("--out", type=Path, default=ROOT / "work" / "cogs",
                    help="where the COG, its sidecar and the documents go")
    ap.add_argument("--threads", type=int, default=os.cpu_count() or 2)
    ap.add_argument("--facts-only", action="store_true",
                    help="only add the local zip's sha256 and the release date to an "
                         "existing state")
    ap.add_argument("--sidecar-only", action="store_true",
                    help="only rewrite an existing COG's sidecar with NASS's full table, "
                         "from the extracted GeoTIFF in --work (or the sidecar already "
                         "there), and update the state")
    ap.add_argument("--keep", action="store_true",
                    help="keep the zip and the extracted GeoTIFF")
    args = ap.parse_args()
    for year in args.years:
        if args.facts_only:
            path = STATE / f"cdl-{year}.json"
            state = json.loads(path.read_text())
            zpath = args.work / "zips" / f"{year}_30m_cdls.zip"
            if zpath.stat().st_size != state["source"]["size"]:
                raise SystemExit(f"{zpath} is not the zip the state describes")
            state["source"].update(source_facts(year, zpath))
            path.write_text(json.dumps(state, indent=1) + "\n")
            continue
        if args.sidecar_only:
            path = STATE / f"cdl-{year}.json"
            state = json.loads(path.read_text())
            tif = args.work / "src" / str(year) / f"{year}_30m_cdls.tif"
            cog = args.out / str(year) / state["cog"]["name"]
            if digests(cog)["sha256"] != state["cog"]["sha256"]:
                raise SystemExit(f"{cog} is not the COG the state describes")
            # The extracted GeoTIFF when it is still here; otherwise the table
            # already beside the COG (a scratch disk that was wiped), which
            # must still have more than the name columns.
            rat = gdalinfo(tif if tif.exists() else cog).get("rat")
            if not tif.exists() and not has_histogram(rat):
                raise SystemExit(f"{year}: no extracted GeoTIFF in {tif.parent}, and the "
                                 "existing sidecar lacks NASS's Histogram column")
            write_sidecar(cog, rat)
            check_sidecar(cog, rat)
            aux = Path(str(cog) + ".aux.xml")
            state["aux"] = {"name": aux.name, **digests(aux), "written": now()}
            path.write_text(json.dumps(state, indent=1) + "\n")
            print(f"{year}: sidecar rewritten ({state['aux']['size']:,} bytes)")
            continue
        convert(year, args.work, args.out, args.threads, args.keep)
    return 0


if __name__ == "__main__":
    sys.exit(main())
