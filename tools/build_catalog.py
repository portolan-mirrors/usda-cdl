"""Generate the whole catalog tree from the year states.

Inputs, all small and tracked in git:

* ``state/cdl-<year>.json``: one per year, written by tools/convert.py and
  tools/make_overview.py (NASS's zip headers and sha256, the COG's size,
  digests and grid, the classes and their pixel counts, the overviews);
* ``catalog/cdl-30m/thumbnail.png`` from tools/make_thumbnail.py, and
  ``catalog/_assets/icon.png`` from tools/icon.py.

Outputs under ``catalog/``: the root catalog, the ``cdl-30m`` collection, one
subcatalog per NASS production method, one item per year, the collection's
``items.parquet`` (stac-geoparquet), every README.md and AGENTS.md, and the two
styles. With ``--data DIR`` (the directory tools/convert.py wrote), each
year's COG, sidecar, overviews and NASS documents are hard-linked into its
item directory, so tools/publish.py uploads them; git ignores them. Running
it twice gives identical bytes.

    python tools/build_catalog.py --data work/cogs
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
import tempfile
from urllib.parse import urljoin
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
from upstream import RELEASE_PAGE  # noqa: E402

CATALOG = ROOT / "catalog"
STATE = ROOT / "state"
COLL = "cdl-30m"
PUBLIC = "https://data.source.coop/portolan-mirrors/usda-cdl"
HOSTING = "https://source.coop/portolan-mirrors/usda-cdl"
REPO = "https://github.com/portolan-mirrors/usda-cdl"
BROWSER = "https://browser.portolan-sdi.org/#/external/"
CONTACT = "nissim@radiant.earth"
ICECHUNK = "https://source.coop/chill/usda-cropland-data-layer"
FAQ = "https://www.nass.usda.gov/Research_and_Science/Cropland/sarsfaqs2.php"
META_PAGE = "https://www.nass.usda.gov/Research_and_Science/Cropland/metadata/meta.php"
META_2025 = ("https://www.nass.usda.gov/Research_and_Science/Cropland/metadata/"
             "metadata_CDL25_FGDC-STD-001-1998.htm")
CODES_XLSX = ("https://www.nass.usda.gov/sites/default/files/Research_and_Science/"
              "Cropland/docs/cdl_codes_names.xlsx")
CROS = "https://croplandcros.scinet.usda.gov/"
GOV_WORKS = "https://www.usa.gov/government-copyright"
IA_CORN = ("https://www.nass.usda.gov/sites/default/files/Statistics_by_State/Iowa/"
           "Publications/County_Estimates/2024/IA-CtyEst-Corn-02-24.pdf")
TIGERWEB = ("https://tigerweb.geo.census.gov/arcgis/rest/services/TIGERweb/State_County/"
            "MapServer/1/query?where=GEOID%3D%2719169%27&outFields=NAME&outSR=4326&f=geojson")
PORTOLAN_SCHEMA = "https://schemas.portolan-sdi.org/portolan/v0.3.0/schema.json"
EXT = {
    "classification": "https://stac-extensions.github.io/classification/v2.0.0/schema.json",
    "file": "https://stac-extensions.github.io/file/v2.1.0/schema.json",
    "proj": "https://stac-extensions.github.io/projection/v2.0.0/schema.json",
    "raster": "https://stac-extensions.github.io/raster/v2.0.0/schema.json",
    "sci": "https://stac-extensions.github.io/scientific/v1.0.0/schema.json",
    "item_assets": "https://stac-extensions.github.io/item-assets/v1.0.0/schema.json",
    "contacts": "https://stac-extensions.github.io/contacts/v1.0.0/schema.json",
}
COG = "image/tiff; application=geotiff; profile=cloud-optimized"

# NASS's production methods, from its FAQ: "Beginning in 2024, the CDL
# spatial resolution has increased to 10-meters. The 2008 to 2023 CDLs have a
# spatial resolution of 30-meters." The 2024 and 2025 zips' ReadMe: "The
# 30-meter version is a nearest neighbor resampling of the official 10-meter
# CDL."
ERAS = [
    {"id": "classified-30m", "first": 2008, "last": 2023,
     "title": "2008 to 2023: classified at 30 m",
     "short": "classified at 30 m",
     "method": ("NASS classified these years at 30 m. Its FAQ: \"The 2008 to 2023 CDLs have a "
                "spatial resolution of 30-meters.\" Each zip holds the GeoTIFF NASS produced, "
                "PackBits-compressed, with external `.ovr` pyramids.")},
    {"id": "resampled-from-10m", "first": 2024, "last": None,
     "title": "2024 onward: resampled from the 10 m CDL",
     "short": "resampled from the 10 m CDL",
     "method": ("From 2024 NASS classifies at 10 m with a random forest in Google Earth Engine. "
                "The 30 m files are, in the words of the ReadMe in each zip, \"a nearest "
                "neighbor resampling of the official 10-meter CDL\", offered \"to maintain "
                "consistency with historical CDL data\". The 10 m files are not in this "
                "mirror.")},
]

# NASS's data dictionary ("cross reference list of the categorization codes"
# in the FGDC metadata) files every code under one of these headings.
GROUPS = [((0, 0), "NO DATA, BACKGROUND"), ((1, 60), "CROPS"), ((61, 65), "NON-CROP"),
          ((66, 80), "CROPS"), ((81, 109), "OTHER"), ((110, 195), "NLCD-DERIVED CLASSES"),
          ((196, 255), "CROPS")]


def group_of(value: int) -> str:
    for (lo, hi), name in GROUPS:
        if lo <= value <= hi:
            return name
    raise ValueError(value)


# ---------------------------------------------------------------- helpers

def multihash(sha256_hex: str) -> str:
    return "1220" + sha256_hex


def era_of(year: int) -> dict:
    for era in ERAS:
        if year >= era["first"] and (era["last"] is None or year <= era["last"]):
            return era
    raise SystemExit(f"no production era holds {year}")


def browser(rel_json: str) -> str:
    return BROWSER + f"{PUBLIC}/{rel_json}".removeprefix("https://")


def nav_links(rel_json: str) -> list[dict]:
    return [
        {"rel": "alternate", "href": browser(rel_json), "type": "text/html",
         "title": "Open in the data browser"},
        {"rel": "vcs", "href": REPO, "type": "text/html", "title": "Source repository"},
        {"rel": "issues", "href": f"{REPO}/issues", "type": "text/html",
         "title": "Report a problem"},
        {"rel": "about", "href": HOSTING, "type": "text/html",
         "title": "Hosting repository on Source Cooperative"},
    ]


def nav_line(rel_json: str) -> str:
    return (f"[Open in data browser]({browser(rel_json)}) · [Source repository]({REPO}) · "
            f"[Report a problem]({REPO}/issues) · [Hosting repository]({HOSTING})")


def doc_links(readme: str, agents: str) -> list[dict]:
    return [
        {"rel": "describedby", "href": "./README.md", "type": "text/markdown", "title": readme},
        {"rel": "agents", "href": "./AGENTS.md", "type": "text/markdown", "title": agents},
    ]


LICENSE_LINKS = [
    {"rel": "license", "href": META_2025, "type": "text/html",
     "title": "NASS CDL metadata, Use_Constraints: \"considered public domain and free to "
              "redistribute\""},
    {"rel": "license", "href": GOV_WORKS, "type": "text/html",
     "title": "U.S. government works are not subject to copyright in the United States"},
]


def write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text.rstrip() + "\n")


def dump(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n")


def fmt(n: int) -> str:
    return f"{n:,}"


# ---------------------------------------------------------------- years

class Year:
    def __init__(self, state: dict):
        self.state = state
        self.year = state["year"]
        self.id = f"cdl-{self.year}"
        self.era = era_of(self.year)
        self.dir = f"{COLL}/{self.era['id']}/{self.id}"
        self.start = f"{self.year}-01-01T00:00:00Z"
        self.end = f"{self.year}-12-31T23:59:59Z"
        self.title = f"Cropland Data Layer {self.year}, 30 m"

    @property
    def updated(self) -> str:
        """When this year's published files last changed: the conversion, or
        a later rewrite of the sidecar alone (convert.py --sidecar-only)."""
        aux = self.state.get("aux") or {}
        return max(self.state["converted"], aux.get("written", ""))

    @property
    def classes(self) -> list[dict]:
        return self.state["classes"]

    def files(self) -> list[tuple[str, dict]]:
        """(path relative to the item directory, digest record) of every hosted file."""
        s = self.state
        out = [(s["cog"]["name"], s["cog"])]
        if s.get("aux"):
            out.append((s["aux"]["name"], s["aux"]))
        for ov in (s.get("overviews") or {}).values():
            out.append((ov["name"], ov))
        out += [(f"metadata/{d['name']}", d) for d in s["docs"]]
        return out


def class_entry(c: dict) -> dict:
    v = c["value"]
    entry = {"value": v, "name": slug(c["name"]), "title": c["name"],
             "color_hint": c["rgb"],
             "description": f"NASS code {v}, \"{c['name']}\", in NASS's \"{group_of(v)}\" group."}
    if v == 0:
        entry["nodata"] = True
        entry["description"] = ("NASS code 0, \"Background\": outside the conterminous United "
                                "States. NASS's data dictionary files it as \"NO DATA, "
                                "BACKGROUND\"; the COGs declare 0 as nodata.")
    return entry


def slug(name: str) -> str:
    out = "".join(ch.lower() if ch.isalnum() else "_" for ch in name.strip())
    while "__" in out:
        out = out.replace("__", "_")
    return out.strip("_")


def all_classes(years: list[Year]) -> list[dict]:
    """Every code any year names, with the newest year's name and colour. Names
    never change (name_changes holds the build back if one does), but colours
    do, slightly in most years and outright for a few codes (colour_note says
    which). Each item keeps its own year's colours in its data asset's
    classification:classes."""
    seen: dict[int, dict] = {}
    for y in sorted(years, key=lambda y: y.year):
        for c in y.classes:
            seen[c["value"]] = c
    return [class_entry(seen[v]) for v in sorted(seen)]


def colour_note(years: list[Year]) -> str:
    """What the state files say about colour changes between years, as prose."""
    def channels(rgb: str) -> tuple[int, ...]:
        return tuple(int(rgb[i:i + 2], 16) for i in (0, 2, 4))

    newest: dict[int, str] = {}
    for y in sorted(years, key=lambda y: y.year):
        for c in y.classes:
            newest[c["value"]] = c["rgb"]
    small = 0
    black: dict[int, list[int]] = {}
    outright: dict[int, list[int]] = {}
    for v, rgb in newest.items():
        ref = channels(rgb)
        varied = False
        for y in years:
            c = next((c for c in y.classes if c["value"] == v), None)
            if c is None or c["rgb"] == rgb:
                continue
            varied = True
            if c["rgb"] == "000000":
                black.setdefault(v, []).append(y.year)
            elif max(abs(a - b) for a, b in zip(channels(c["rgb"]), ref)) > 16:
                outright.setdefault(v, []).append(y.year)
        small += varied
    parts = [f"{small} of {len(newest)} codes have a colour in some year that differs from "
             "the newest year's, almost always by a few levels"]
    by_years: dict[str, list[int]] = {}
    for v, ys in black.items():
        by_years.setdefault(spans(ys), []).append(v)
    if by_years:
        parts.append("black (`#000000`) in some years: " + "; ".join(
            f"code{'s' if len(vs) > 1 else ''} {', '.join(map(str, sorted(vs)))} in {span}"
            for span, vs in sorted(by_years.items(), key=lambda kv: min(kv[1]))))
    if outright:
        parts.append("another colour outright: " + "; ".join(
            f"code {v} in {spans(ys)}" for v, ys in sorted(outright.items())))
    return "; ".join(parts) + "."


def spans(ys: list[int]) -> str:
    """2008-2017, 2019 style ranges of consecutive years."""
    runs: list[list[int]] = []
    for y in sorted(ys):
        if runs and y == runs[-1][-1] + 1:
            runs[-1].append(y)
        else:
            runs.append([y])
    return ", ".join(f"{r[0]}" if len(r) == 1 else f"{r[0]}-{r[-1]}" for r in runs)


def grid_groups(years: list[Year]) -> str:
    """Which years share a grid (shape and origin), from the states."""
    groups: dict[tuple, list[int]] = {}
    for y in years:
        cog = y.state["cog"]
        groups.setdefault((tuple(cog["shape"]), cog["transform"][2], cog["transform"][5]),
                          []).append(y.year)
    return "; ".join(f"{spans(ys)}: {shape[0]:,} x {shape[1]:,} pixels"
                     for (shape, _, _), ys in sorted(groups.items(), key=lambda kv: min(kv[1])))


def grid_note(years: list[Year]) -> str:
    if ";" not in grid_groups(years):
        return f"Every year has the same grid ({grid_groups(years).split(': ')[1]})."
    return f"The grids are not all the same ({grid_groups(years)})."


def legacy_note(years: list[Year], code: int | None, kind: str) -> str:
    """Generated notes on the pre-2014 codes. kind "name": the years whose
    attribute table still names `code`. kind "pixels": the non-crop and
    other codes (61-65, 81-109) that hold pixels in fewer than half the
    years, with those years."""
    if kind == "name":
        ys = [y.year for y in years if any(c["value"] == code for c in y.classes)]
        if not ys:
            return f"No year's attribute table names code {code} any more."
        return f"Code {code} still has a name in the attribute tables of {spans(ys)}."
    rows = []
    for v in sorted({c["value"] for y in years for c in y.classes}):
        if not (61 <= v <= 65 or 81 <= v <= 109):
            continue
        ys = [y.year for y in years for c in y.classes if c["value"] == v and c["pixels"]]
        if ys and len(ys) < len(years) / 2:
            name = next(c["name"] for y in years for c in y.classes if c["value"] == v)
            rows.append(f"{v} {name} ({spans(ys)})")
    if not rows:
        return "No year uses the legacy non-crop codes."
    return ("Legacy non-crop codes still hold pixels in some years: " + "; ".join(rows)
            + ". Include them in forest, wetland or other totals for those years.")


def claim_sql(sql: str) -> str:
    """A claim check for the line above: a query whose rows would disprove it.
    tests/test_doc_queries.py runs it. Only SQL goes inside the comment."""
    return f"<!--\n{sql}\n-->"


def name_changes(years: list[Year]) -> list[str]:
    names: dict[int, set] = {}
    for y in years:
        for c in y.classes:
            names.setdefault(c["value"], set()).add(c["name"].strip())
    return [f"code {v}: {sorted(n)}" for v, n in sorted(names.items()) if len(n) > 1]


def citation(y: Year) -> str:
    released = y.state["source"].get("released")
    date = released.replace("-", "") if released else str(y.year)
    return (f"United States Department of Agriculture (USDA) National Agricultural Statistics "
            f"Service (NASS), {date}, {y.year} Cropland Data Layer: USDA NASS, USDA NASS "
            "Marketing and Information Services Office, Washington, D.C.")


# ---------------------------------------------------------------- items

def item_for(y: Year) -> dict:
    s = y.state
    cog = s["cog"]
    w, so, e, n = s.get("footprint") or cog["bbox"]
    released = s["source"].get("released")
    assets = {
        "data": {
            "href": f"./{cog['name']}",
            "type": COG,
            # Also "visual": the COG keeps NASS's colour table, so it draws in
            # NASS's colours as it is, at every zoom (it has internal overviews).
            "roles": ["data", "visual"],
            "title": f"Cropland Data Layer {y.year}, 30 m class codes (COG)",
            "description": (
                f"NASS's national 30 m CDL for {y.year} ({y.era['short']}), converted from "
                f"`{s['source']['member']}` in NASS's zip to a cloud-optimized GeoTIFF: one "
                "uint8 band of NASS class codes, NASS's colour table embedded, DEFLATE, "
                "512 px blocks, internal overviews by mode resampling, nodata 0 "
                "(Background), CRS tagged EPSG:5070. Every pixel was compared with NASS's "
                "file after conversion."),
            "file:size": cog["size"],
            "file:checksum": multihash(cog["sha256"]),
            "data_type": "uint8",
            "nodata": 0,
            "raster:spatial_resolution": 30,
            "raster:sampling": "area",
            "classification:classes": [class_entry(c) for c in y.classes],
        },
    }
    if s.get("aux"):
        assets["attributes"] = {
            "href": f"./{s['aux']['name']}",
            "type": "application/xml",
            "roles": ["metadata"],
            "title": "Raster attribute table (GDAL .aux.xml sidecar)",
            "description": ("NASS's class names and per-class pixel histogram, copied by GDAL "
                            "from the attribute table that ships with NASS's GeoTIFF. GDAL "
                            "reads it automatically when it sits beside the COG."),
            "file:size": s["aux"]["size"],
            "file:checksum": multihash(s["aux"]["sha256"]),
        }
    for key, ov in (s.get("overviews") or {}).items():
        crops = key == "overview-crops"
        assets[key] = {
            "href": f"./{ov['name']}",
            "type": COG,
            # Not "visual": portolan-browser draws the item's best-scored COG
            # (visual 8, overview 4), and the item page must draw the 30 m
            # class codes, not this 611 m picture. The data asset is visual.
            "roles": ["overview"],
            "title": (f"Crops only, {y.year}, web overview (about 611 m at the equator)" if crops
                      else f"All classes, {y.year}, web overview (about 611 m at the equator)"),
            "description": (
                ("Only the codes NASS files under \"CROPS\" (1-60, 66-80, 196-255), " if crops
                 else "Every class, ")
                + "8-bit RGBA in NASS's colours, alpha 0 elsewhere, in Web Mercator at zoom 8. "
                "Built from the COG's mode overviews by tools/make_overview.py. Its pixels are "
                "colours, not class codes: use the data asset for analysis."),
            "file:size": ov["size"],
            "file:checksum": multihash(ov["sha256"]),
            "proj:code": "EPSG:3857",
            "proj:shape": ov["shape"],
            "proj:bbox": grid_bbox(ov),
            "gsd": grid_gsd(ov),
            "proj:transform": ov["transform"],
            "data_type": "uint8",
            "bands": rgba_bands(crops),
        }
    assets["source"] = {
        "href": s["source"]["url"],
        "type": "application/zip",
        "roles": ["source"],
        "title": f"NASS's {y.year} national 30 m CDL zip (linked in place)",
        "description": ("The zip this item was converted from, on NASS's release page. It holds "
                        "the GeoTIFF, its attribute table and NASS's metadata. A zip member is "
                        "deflated, so it cannot be read by range."),
        "file:size": s["source"]["size"],
        **({"file:checksum": multihash(s["source"]["sha256"])}
           if s["source"].get("sha256") else {}),
    }
    for d in s["docs"]:
        key, typ, roles, title = doc_asset(d["name"], y.year)
        assets[key] = {"href": f"./metadata/{d['name']}", "type": typ, "roles": roles,
                       "title": title,
                       "description": (f"Copied unchanged from NASS's {y.year} zip "
                                       f"(`{d['name']}`)."),
                       "file:size": d["size"], "file:checksum": multihash(d["sha256"])}
    props = {
        "title": y.title,
        "description": (f"NASS's crop-specific land cover map of the conterminous United States "
                        f"for the {y.year} growing season, {y.era['short']}."),
        "datetime": None,
        "start_datetime": y.start,
        "end_datetime": y.end,
        "proj:code": "EPSG:5070",
        "proj:shape": cog["shape"],
        "proj:transform": cog["transform"],
        "proj:bbox": cog["bbox_5070"],
        "gsd": 30,
        "cdl:year": y.year,
        "cdl:production": y.era["id"],
        "cdl:released": released,
        "cdl:source_updated": s["source"]["last_modified"],
        "sci:citation": citation(y),
    }
    return {
        "type": "Feature",
        "stac_version": "1.1.0",
        "stac_extensions": [PORTOLAN_SCHEMA, EXT["proj"], EXT["file"], EXT["raster"],
                            EXT["classification"], EXT["sci"]],
        "id": y.id,
        "collection": COLL,
        "bbox": [w, so, e, n],
        "geometry": {"type": "Polygon", "coordinates": [[
            [w, so], [e, so], [e, n], [w, n], [w, so]]]},
        "properties": props,
        "links": [
            {"rel": "root", "href": "../../../catalog.json", "type": "application/json",
             "title": "USDA NASS Cropland Data Layer"},
            {"rel": "parent", "href": "../catalog.json", "type": "application/json",
             "title": y.era["title"]},
            {"rel": "collection", "href": "../../collection.json", "type": "application/json",
             "title": "Cropland Data Layer, 30 m, annual"},
            *LICENSE_LINKS,
            {"rel": "via", "href": RELEASE_PAGE, "type": "text/html",
             "title": "NASS Cropland Data Layer releases (national download page)"},
            {"rel": "alternate", "href": browser(f"{y.dir}/{y.id}.json"), "type": "text/html",
             "title": "Open in the data browser"},
        ],
        "assets": assets,
    }


def grid_bbox(grid: dict) -> list[float]:
    """[minx, miny, maxx, maxy] of a north-up grid, in its own CRS."""
    a, _, c, _, e, f = grid["transform"][:6]
    rows, cols = grid["shape"]
    return [round(c, 4), round(f + e * rows, 4), round(c + a * cols, 4), round(f, 4)]


def grid_gsd(grid: dict) -> float:
    """The grid's pixel size in its CRS units (for Web Mercator, metres at the equator)."""
    return round(grid["transform"][0], 2)


def rgba_bands(crops: bool) -> list[dict]:
    where = "a crop class" if crops else "a class other than Background"
    return [{"name": "red", "description": "Red of NASS's class colour"},
            {"name": "green", "description": "Green of NASS's class colour"},
            {"name": "blue", "description": "Blue of NASS's class colour"},
            {"name": "alpha", "description": f"255 where the pixel is {where}, 0 elsewhere"}]


GENERIC_META = "Metadata_Cropland-Data-Layer.htm"  # identical in every zip that has it


def doc_asset(name: str, year: int) -> tuple[str, str, list[str], str]:
    low = name.lower()
    if "iso" in low and low.endswith(".xml"):
        return "iso-19115", "application/xml", ["metadata", "iso-19115"], \
            f"NASS ISO 19115-3 metadata, {year} (XML)"
    if low.endswith(".xml"):
        return "fgdc-xml", "application/xml", ["metadata"], f"NASS FGDC metadata, {year} (XML)"
    if low.endswith((".htm", ".html")):
        if "fgdc" in low:
            return "fgdc-html", "text/html", ["metadata"], f"NASS FGDC metadata, {year} (HTML)"
        if name == GENERIC_META:
            return "metadata-html", "text/html", ["metadata"], \
                "NASS CDL metadata page (HTML, the generic page shipped in the zips through 2021)"
        return "metadata-html", "text/html", ["metadata"], f"NASS CDL metadata page, {year} (HTML)"
    if low.endswith(".txt"):
        return "readme", "text/plain", ["metadata"], f"NASS ReadMe for the {year} 30 m CDL"
    raise SystemExit(f"unexpected document {name}")


# ---------------------------------------------------------------- collection

def collection_for(years: list[Year], thumb: Path) -> dict:
    latest = years[-1]
    first = years[0]
    classes = all_classes(years)
    ov = latest.state["overviews"]
    w = min(y.state["footprint"][0] for y in years)
    s = min(y.state["footprint"][1] for y in years)
    e = max(y.state["footprint"][2] for y in years)
    n = max(y.state["footprint"][3] for y in years)
    desc = (
        f"The USDA National Agricultural Statistics Service (NASS) [Cropland Data Layer]"
        f"({FAQ}): an annual 30 m raster of crop-specific land cover for the conterminous "
        f"United States, one item per year from {first.year} to {latest.year}. Each item is "
        "a cloud-optimized GeoTIFF converted from NASS's national download, with NASS's "
        "class codes and colour table kept, its attribute table as a GDAL sidecar, two web "
        "overviews, and NASS's metadata. Read the [agent guide](AGENTS.md) before you count "
        "pixels: NASS warns that pixel counts are downward biased.")
    assets = {
        "items": {
            "href": "./items.parquet",
            "type": "application/vnd.apache.parquet",
            "roles": ["collection-mirror"],
            "title": "Item index (stac-geoparquet)",
            "description": "Every item of this collection, one row per year.",
        },
        "overview": {
            "href": f"./{latest.era['id']}/{latest.id}/{ov['overview']['name']}",
            "type": COG,
            "roles": ["overview", "visual"],
            "title": f"All classes, {latest.year} (newest year), web overview",
            "description": (f"The {latest.year} item's overview: every class in NASS's colours, "
                            "8-bit RGBA, Web Mercator zoom 8. Pixels are colours."),
            "file:size": ov["overview"]["size"],
            "file:checksum": multihash(ov["overview"]["sha256"]),
            "start_datetime": latest.start,
            "end_datetime": latest.end,
            "proj:code": "EPSG:3857",
            "proj:shape": ov["overview"]["shape"],
            "proj:bbox": grid_bbox(ov["overview"]),
            "gsd": grid_gsd(ov["overview"]),
            "proj:transform": ov["overview"]["transform"],
            "data_type": "uint8",
            "bands": rgba_bands(False),
        },
        "style-classes": {
            "href": "./styles/classes.json",
            "type": "application/vnd.mapbox.style+json",
            "roles": ["style", "default"],
            "title": f"All classes, {latest.year}, in NASS's colours",
            "description": ("MapLibre style over the newest year's all-class overview "
                            "(cog:// protocol), in NASS's colour table; Background is "
                            "transparent."),
        },
        "style-crops": {
            "href": "./styles/crops.json",
            "type": "application/vnd.mapbox.style+json",
            "roles": ["style"],
            "title": f"Crops only, {latest.year}, over a basemap",
            "description": ("MapLibre style over the newest year's crops-only overview: the "
                            "codes NASS files under \"CROPS\", in NASS's colours, over Esri World "
                            "Light Gray. Pasture, forest, water and developed land are "
                            "transparent, so the cropland regions stand out."),
        },
    }
    if thumb.exists():
        import hashlib
        data = thumb.read_bytes()
        assets["thumbnail"] = {
            "href": "./thumbnail.png", "type": "image/png", "roles": ["thumbnail"],
            "title": "Thumbnail",
            "description": (f"The Corn Belt in {latest.year} (Iowa, Illinois and neighbours) from "
                            "the all-class overview over Esri World Light Gray. Rendered by "
                            "tools/make_thumbnail.py."),
            "file:size": len(data),
            "file:checksum": "1220" + hashlib.sha256(data).hexdigest(),
        }
    for key, path in (("style-classes", "styles/classes.json"),
                      ("style-crops", "styles/crops.json")):
        p = CATALOG / COLL / path
        if p.exists():
            import hashlib
            data = p.read_bytes()
            assets[key]["file:size"] = len(data)
            assets[key]["file:checksum"] = "1220" + hashlib.sha256(data).hexdigest()
    updated = max(y.updated for y in years)
    return {
        "type": "Collection",
        "stac_version": "1.1.0",
        "stac_extensions": [PORTOLAN_SCHEMA, EXT["item_assets"], EXT["classification"],
                            EXT["file"], EXT["proj"], EXT["raster"], EXT["sci"],
                            EXT["contacts"]],
        "id": COLL,
        "title": "Cropland Data Layer, 30 m, annual",
        "description": desc,
        "keywords": ["Cropland Data Layer", "CDL", "USDA", "NASS", "crop type", "crop mapping",
                     "land cover", "agriculture", "conterminous United States", "30 m",
                     "annual", "Landsat", "Sentinel-2"],
        "license": "other",
        "providers": [
            {"name": "USDA National Agricultural Statistics Service (NASS)",
             "roles": ["producer", "licensor", "processor"],
             "url": "https://www.nass.usda.gov/Research_and_Science/Cropland/SARS1a.php",
             "description": ("Produces the Cropland Data Layer (Research and Development "
                             "Division, Spatial Analysis Research Section) and publishes it "
                             "on its release page and CroplandCROS.")},
            {"name": "Portolan Mirrors", "roles": ["host"], "url": HOSTING, "email": CONTACT,
             "description": ("Converts NASS's national GeoTIFFs to COGs and hosts them with "
                             "the item JSON, item index, overviews and documentation.")},
        ],
        "contacts": [{"name": "Portolan Mirrors", "organization": "Portolan Mirrors",
                      "roles": ["maintainer"], "emails": [{"value": CONTACT}]}],
        "extent": {"spatial": {"bbox": [[w, s, e, n]]},
                   "temporal": {"interval": [[first.start, latest.end]]}},
        "updated": updated,
        "cdl:source_updated": max(y.state["source"]["last_modified"] for y in years),
        "sci:citation": citation(latest),
        "summaries": {
            "cdl:year": [y.year for y in years],
            "cdl:production": [e["id"] for e in ERAS],
            "gsd": [30],
            "proj:code": ["EPSG:5070"],
        },
        "item_assets": {
            "data": {"type": COG, "roles": ["data", "visual"], "title": "Class codes, 30 m (COG)",
                     "data_type": "uint8", "nodata": 0, "raster:spatial_resolution": 30,
                     "classification:classes": classes},
            "attributes": {"type": "application/xml", "roles": ["metadata"],
                           "title": "Raster attribute table (GDAL .aux.xml sidecar)"},
            "overview": {"type": COG, "roles": ["overview"],
                         "title": "All classes, web overview"},
            "overview-crops": {"type": COG, "roles": ["overview"],
                               "title": "Crops only, web overview"},
            "source": {"type": "application/zip", "roles": ["source"],
                       "title": "NASS's national 30 m CDL zip"},
        },
        "links": [
            {"rel": "root", "href": "../catalog.json", "type": "application/json",
             "title": "USDA NASS Cropland Data Layer"},
            {"rel": "parent", "href": "../catalog.json", "type": "application/json",
             "title": "USDA NASS Cropland Data Layer"},
            *doc_links("Collection README", "Collection agent guide"),
            *LICENSE_LINKS,
            {"rel": "via", "href": RELEASE_PAGE, "type": "text/html",
             "title": "NASS Cropland Data Layer releases (national download page)"},
            {"rel": "via", "href": FAQ, "type": "text/html",
             "title": "NASS CDL frequently asked questions and metadata summary"},
            {"rel": "cite-as", "href": META_PAGE, "type": "text/html",
             "title": "NASS CDL metadata page (citation, accuracy by state)"},
            {"rel": "related", "href": ICECHUNK, "type": "text/html",
             "title": ("USDA NASS CDL as an Icechunk Zarr store, 30 m and 10 m (a separate "
                       "Source Cooperative product by Colin Hill, not part of this catalog)")},
            {"rel": "related", "href": CROS, "type": "text/html",
             "title": "CroplandCROS: NASS's web map, statistics and clip-and-download tool"},
            *[{"rel": "child", "href": f"./{e['id']}/catalog.json", "type": "application/json",
               "title": e["title"]} for e in ERAS if any(y.era is e for y in years)],
            *nav_links(f"{COLL}/collection.json"),
        ],
        "assets": assets,
    }


def style_for(latest: Year, crops: bool) -> dict:
    name = "overview-crops.tif" if crops else "overview.tif"
    url = f"cog://{PUBLIC}/{latest.dir}/{name}"
    sources = {
        "cdl": {"type": "raster", "tileSize": 256, "url": url,
                "attribution": "USDA National Agricultural Statistics Service, Cropland Data Layer"},
    }
    layers = [{"id": "cdl", "type": "raster", "source": "cdl",
               "paint": {"raster-resampling": "nearest"}}]
    if crops:
        sources = {"basemap": {
            "type": "raster", "tileSize": 256,
            "attribution": "Esri, HERE, Garmin, (c) OpenStreetMap contributors",
            "tiles": ["https://services.arcgisonline.com/ArcGIS/rest/services/Canvas/"
                      "World_Light_Gray_Base/MapServer/tile/{z}/{y}/{x}"]}, **sources}
        layers = [{"id": "basemap", "type": "raster", "source": "basemap"}, *layers]
    what = ("the codes NASS files under \"CROPS\" (1-60, 66-80, 196-255) over Esri World Light "
            "Gray; other classes are transparent" if crops else
            "every class in NASS's colour table; Background is transparent")
    return {
        "version": 8,
        "name": f"Cropland Data Layer {latest.year}: " + ("crops only" if crops else "all classes"),
        "metadata": {"portolan:description": (
            f"The {latest.year} CDL web overview: {what}. Needs maplibre-cog-protocol for "
            "cog:// sources.")},
        "sources": sources,
        "layers": layers,
    }


# ---------------------------------------------------------------- docs

def legend_table(years: list[Year]) -> str:
    rows = ["| Code | Class | NASS group | Colour | Years present |", "|---:|---|---|---|---|"]
    present: dict[int, list[int]] = {}
    for y in years:
        for c in y.classes:
            if c["pixels"]:
                present.setdefault(c["value"], []).append(y.year)
    for c in all_classes(years):
        ys = present.get(c["value"], [])
        span = ("none" if not ys else f"{ys[0]}" if len(ys) == 1 else
                f"{ys[0]}-{ys[-1]}" if len(ys) == ys[-1] - ys[0] + 1 else
                f"{len(ys)} of {len(years)}")
        if c["value"] == 0:
            span = "every year (outside CONUS)"
        rows.append(f"| {c['value']} | {c['title']} | {group_of(c['value'])} | "
                    f"`#{c['color_hint']}` | {span} |")
    return "\n".join(rows)


def year_table(years: list[Year]) -> str:
    rows = ["| Year | Production | NASS release date | COG size | Grid (rows x columns) |",
            "|---|---|---|---:|---|"]
    for y in years:
        s = y.state
        rows.append(f"| [{y.year}]({browser(f'{y.dir}/{y.id}.json')}) | {y.era['short']} | "
                    f"{s['source'].get('released') or 'not stated'} | "
                    f"{s['cog']['size'] / 1e9:.2f} GB | "
                    f"{fmt(s['cog']['shape'][0])} x {fmt(s['cog']['shape'][1])} |")
    return "\n".join(rows)


STORY_PY = '''import duckdb, json, urllib.request
import numpy as np, rasterio
from rasterio.features import geometry_mask
from rasterio.warp import transform_geom
from rasterio.windows import from_bounds

# The 2023 item's COG, from the item index.
href = duckdb.execute("""
    SELECT assets.data.href FROM read_parquet('{items}')
    WHERE id = 'cdl-2023'
""").fetchone()[0]

# Story County, Iowa (GEOID 19169) from the Census Bureau's TIGERweb service.
county = json.load(urllib.request.urlopen("{tiger}"))["features"][0]["geometry"]
shape = transform_geom("EPSG:4326", "EPSG:5070", county)

with rasterio.open(href) as src:
    xs = [x for ring in shape["coordinates"] for x, _ in ring]
    ys = [y for ring in shape["coordinates"] for _, y in ring]
    win = from_bounds(min(xs), min(ys), max(xs), max(ys), src.transform).round_offsets().round_lengths()
    codes = src.read(1, window=win)
    inside = geometry_mask([shape], codes.shape, src.window_transform(win), invert=True)

corn_pixels = int(((codes == 1) & inside).sum())
acres = corn_pixels * 900 / 4046.8564224
print(f"corn pixels: {{corn_pixels:,}}  acres: {{acres:,.0f}}")
print(f"NASS planted (all purposes) 152,500 acres: {{acres / 152500 - 1:+.1%}}")
'''


def story_block() -> str:
    return STORY_PY.format(items=f"{PUBLIC}/{COLL}/items.parquet", tiger=TIGERWEB)


def collection_readme(years: list[Year], story: dict | None) -> str:
    latest, first = years[-1], years[0]
    n = len(years)
    out = [
        "# Cropland Data Layer, 30 m, annual",
        "",
        nav_line(f"{COLL}/collection.json"),
        "",
        f"The [Cropland Data Layer]({FAQ}) (CDL) is the USDA National Agricultural Statistics "
        "Service's map of what was grown where in the conterminous United States, one map per "
        "growing season. NASS states its purpose: \"to use satellite imagery to (1) provide "
        "supplemental acreage estimates to the Agricultural Statistics Board for the state's "
        "major commodities and (2) produce digital, crop-specific, categorized geo-referenced "
        "output products.\" NASS trains the crop classes on farmers' reports to the Farm Service "
        "Agency (the Common Land Unit program) and the non-crop classes on the USGS National "
        "Land Cover Database, and adds that \"in no case are farmer reported data revealed or "
        "derivable from the public use Cropland Data Layer.\"",
        "",
        f"This collection holds {n} items, one per year from {first.year} to {latest.year}, "
        "each a national 30 m cloud-optimized GeoTIFF converted from NASS's download. The "
        "agent guide is [AGENTS.md](AGENTS.md).",
        "",
        claim_sql(f"""SELECT y FROM range({first.year}, {latest.year + 1}) t(y)
WHERE y NOT IN (SELECT "cdl:year" FROM read_parquet('{PUBLIC}/{COLL}/items.parquet'))
UNION ALL
SELECT "cdl:year" FROM read_parquet('{PUBLIC}/{COLL}/items.parquet')
GROUP BY 1 HAVING count(*) > 1 OR min("cdl:year") NOT BETWEEN {first.year} AND {latest.year}
UNION ALL
SELECT "cdl:year" FROM read_parquet('{PUBLIC}/{COLL}/items.parquet')
WHERE ("cdl:year" >= {ERAS[1]['first']}) <> ("cdl:production" = '{ERAS[1]['id']}')"""),
        "",
        "## What is in each item",
        "",
        "| Asset | What it is |",
        "|---|---|",
        "| `data` | The class codes: one uint8 band, NASS's colour table embedded, nodata 0, EPSG:5070, 30 m |",
        "| `attributes` | NASS's attribute table (class names, pixel histogram) as a GDAL `.aux.xml` sidecar |",
        "| `overview`, `overview-crops` | Web Mercator RGBA pictures for maps: all classes, and crop classes only |",
        "| `source` | NASS's zip, linked in place on the release page |",
        "| `metadata-html`, `fgdc-html`, `fgdc-xml`, `iso-19115`, `readme` | NASS's metadata from the zip, copied unchanged (which ones depends on the year) |",
        "",
        "The items sit in two subcatalogs, by NASS's production method:",
        "",
        *[f"- [{e['title']}]({browser(f'{COLL}/{e['id']}/catalog.json')}): "
          f"{e['method']}" for e in ERAS if any(y.era is e for y in years)],
        "",
        year_table(years),
        "",
        grid_note(years) + " Every grid has 30 m pixels on the same lattice (corners at odd "
        "multiples of 15 m in EPSG:5070), so a pixel of one year lines up with the same pixel "
        "of every other; each item's `proj:transform` has its grid.",
        "",
        claim_sql(f"""SELECT id FROM read_parquet('{PUBLIC}/{COLL}/items.parquet')
WHERE "proj:transform"[1] <> 30 OR "proj:transform"[5] <> -30
   OR abs("proj:transform"[3]) % 30 <> 15 OR abs("proj:transform"[6]) % 30 <> 15"""),
        "",
        "## Quickstart",
        "",
        "Count the corn pixels of Story County, Iowa, in 2023, and compare them with NASS's "
        f"county estimate ([2023 Corn County Estimates, Iowa]({IA_CORN}): 152,500 acres "
        "planted for all purposes). It reads only the county's window of the COG.",
        "",
        "```python",
        story_block().rstrip(),
        "```",
        "",
    ]
    if story:
        out += [f"It printed, on {story['date']}:", "", "```text", story["output"].rstrip(), "```",
                "", "One county and one year say little about others. NASS's FAQ: \"Pixel "
                "counting is usually downward biased when compared to the official "
                "estimates.\" Treat a count as a raw number, not an estimate.", ""]
    out += [
        "## Classes",
        "",
        f"The class dictionary below is NASS's: codes and names from the attribute table in "
        "each year's GeoTIFF, colours from its embedded colour table, groups from the "
        f"\"cross reference list of the categorization codes\" in [NASS's metadata]({META_2025}). "
        "NASS also publishes it as a spreadsheet "
        f"([cdl_codes_names.xlsx]({CODES_XLSX})). NASS's FAQ: \"All category codes, class names "
        "and legend colors are standardized and consistent for all states and all years of "
        "the Cropland Data Layer Program.\" Codes and names are. Colours are not identical: "
        + colour_note(years) + " The table shows the newest year's colours; each item's "
        "`classification:classes` has its own year's exact colours. Codes with no name in "
        "any year are not listed. "
        "\"Years present\" counts years with at least one pixel of the class.",
        "",
        legend_table(years),
        "",
        "## Accuracy and limitations",
        "",
        "- NASS: \"The Producer's Accuracy is generally 85% to 95% correct for the major "
        "crop-specific land cover categories.\" Accuracy by state, class and year is in the "
        f"metadata files on [NASS's metadata page]({META_PAGE}); this mirror does not copy "
        "those tables.",
        "- NASS: \"The accuracy of the CDL non-agricultural land cover classes are entirely "
        "dependent upon the NLCD. Thus, the USDA NASS recommends that users consider the NLCD "
        "for studies involving non-agricultural land cover.\"",
        "- Pixel counts are not acreage estimates. NASS's FAQ: \"Counting pixels and "
        "multiplying by the area of each pixel will result in biased area estimates and should "
        "be considered raw numbers needing bias correction.\" NASS's own CDL acreage figures "
        "\"are not simple pixel counting but regression estimates using NASS survey data\".",
        "- Double crops are their own classes (for example 26, \"Dbl Crop WinWht/Soybeans\"). "
        "NASS's FAQ: \"The CDL Program is currently not equipped to monitor triple or quad "
        "cropping practices.\" A winter wheat field \"planted in the Fall of 2009 will be "
        "identified in the 2010 CDL, as we consider the time of harvest as the current year of "
        "production.\"",
        "- From 2024 the 30 m files are resampled from NASS's 10 m map (see above), so 2023 to "
        "2024 differences mix real change with a change of method.",
        "- NASS recoded the 1997 to 2013 archive in January 2014: \"A new category named "
        "Grass/Pasture (code 176) collapses the following historical CDL categories: "
        "Pasture/Grass (code 62), Grassland Herbaceous (code 171), and Pasture/Hay (code 181).\" "
        + legacy_note(years, 62, "name"),
        "- " + legacy_note(years, None, "pixels"),
        "- Hawaii, Alaska and the territories are not in the national files. NASS publishes "
        f"a separate Hawaii CDL ([release page]({RELEASE_PAGE})), not mirrored here.",
        "",
        "## Provenance",
        "",
        f"Each year's zip comes from NASS's [release page]({RELEASE_PAGE}). tools/convert.py "
        "extracts the GeoTIFF and its attribute table, checks the CRS is NAD83 / Conus Albers "
        "and the grid 30 m, writes the COG with `gdal_translate -of COG` (DEFLATE, 512 px "
        "blocks, mode overviews, nodata 0, `-a_srs EPSG:5070`), then reads both files block by "
        "block and stops on any differing pixel. The class codes and colour table are NASS's, "
        "unchanged. tools/make_overview.py builds the overviews. The sha256 of every file, the "
        "zip included, is in the item's `file:checksum`. "
        "The [source repository](" + REPO + ") holds the tools and documents the yearly sync.",
        "",
        "Other copies: [CroplandCROS](" + CROS + ") (NASS's viewer and clip tool), and an "
        f"[Icechunk Zarr store]({ICECHUNK}) of the same years on Source Cooperative, built and "
        "owned by someone else, which this catalog links but does not include.",
        "",
        "## License and citation",
        "",
        "Public domain. NASS's metadata: \"The USDA NASS Cropland Data Layer is considered "
        "public domain and free to redistribute.\" Its use constraint adds that the data are "
        "\"provided to the public as is\" and that \"The USDA NASS does not warrant any "
        "conclusions drawn from these data.\" "
        f"U.S. government works are [not subject to copyright]({GOV_WORKS}) in the United States.",
        "",
        "NASS's metadata gives this citation for the newest year; each item's `sci:citation` "
        "follows the same form with its own year and release date:",
        "",
        f"> {citation(latest)}",
    ]
    return "\n".join(out)


def collection_agents(years: list[Year]) -> str:
    items = f"{PUBLIC}/{COLL}/items.parquet"
    return "\n".join([
        "# Cropland Data Layer, 30 m: agent guide",
        "",
        "One item per year. Each item's `data` asset is a national COG of NASS class codes. "
        "The human README, with the class table and NASS's caveats, is [README.md](README.md).",
        "",
        "## Find a year's file",
        "",
        "Query the item index instead of crawling item JSON. One row per year:",
        "",
        "```sql",
        "SELECT id, \"cdl:year\" AS year, \"cdl:production\" AS production,",
        "       assets.data.href AS cog, assets.data.\"file:size\" AS bytes",
        f"FROM read_parquet('{items}')",
        "ORDER BY year;",
        "```",
        "",
        "The hrefs are absolute HTTPS URLs on data.source.coop, which serves byte ranges and "
        "CORS. No credentials are needed.",
        "",
        "## Reading the rasters",
        "",
        "- CRS: EPSG:5070 (NAD83 / Conus Albers), an equal-area projection, so every pixel is "
        "900 m2 (0.2224 acres). Reproject your geometry to EPSG:5070 rather than the raster to "
        "lon/lat: warping a class map resamples it.",
        "- Values are NASS codes (uint8). 0 is Background, outside CONUS, and is the nodata "
        "value. The code list is `item_assets.data.classification:classes` in collection.json "
        "and in each item's data asset (only the codes that year's table names).",
        "- Grids can differ by year in shape and origin (" + grid_groups(years) + ") but "
        "share one 30 m lattice. Compute windows per year from that item's `proj:transform`; "
        "do not reuse a pixel window across years without it.",
        "- The `overview` and `overview-crops` assets are RGBA pictures in Web Mercator. Never "
        "count their pixels.",
        "- A national year is about 15 to 17 billion pixels: window to your area. The COG's "
        "internal overviews are mode-resampled class codes, so a decimated read (`out_shape=`) "
        "keeps codes valid.",
        "",
        "## Recipe: crop acres in a county",
        "",
        "Corn (code 1) in Story County, Iowa, 2023, against NASS's published county estimate. "
        "DuckDB finds the file; rasterio reads only the county's window:",
        "",
        "```python",
        story_block().rstrip(),
        "```",
        "",
        "To change the crop, use its code (5 Soybeans, 24 Winter Wheat, 2 Cotton). Double crops "
        "with corn (225, 226, 228, 237, 241) are separate codes; add them when you want every "
        "corn field. NASS calls pixel counts \"raw numbers needing bias correction\"; NASS's "
        "official county estimates are in its Quick Stats database.",
        "",
        "## Recipe: change between two years",
        "",
        "Pixel-aligned comparison needs the offset between the two grids:",
        "",
        "```python",
        "import rasterio",
        "from rasterio.windows import from_bounds",
        "",
        f"base = '{PUBLIC}/{COLL}'",
        "bounds = (100005, 1950015, 130005, 1980015)   # EPSG:5070 metres, on the lattice",
        "grids = {}",
        f"for year, era in (({years[-2].year}, '{years[-2].era['id']}'), "
        f"({years[-1].year}, '{years[-1].era['id']}')):",
        "    with rasterio.open(f'{base}/{era}/cdl-{year}/{year}_30m_cdls.tif') as src:",
        "        win = from_bounds(*bounds, src.transform).round_offsets().round_lengths()",
        "        grids[year] = src.read(1, window=win)",
        f"a, b = grids[{years[-2].year}], grids[{years[-1].year}]",
        "print('corn to soybeans:', int(((a == 1) & (b == 5)).sum()), 'pixels')",
        "print('soybeans to corn:', int(((a == 5) & (b == 1)).sum()), 'pixels')",
        "```",
        "",
        "Pixel corners sit at odd multiples of 15 m in every year, so bounds chosen on that "
        "lattice give both years a window over exactly the same pixels.",
        "",
        "## Provenance and freshness",
        "",
        f"Converted from NASS's zips ([release page]({RELEASE_PAGE})); each item records the "
        "zip's size, `Last-Modified` (`cdl:source_updated`) and sha256, and NASS's stated "
        "release date (`cdl:released`). A scheduled job adds each new year; see the "
        f"[repository]({REPO}). Related: NASS's [CroplandCROS]({CROS}) for statistics and "
        f"clipping, and an [Icechunk store]({ICECHUNK}) of the same data with a year "
        "dimension (another publisher's).",
    ])


def era_docs(era: dict, ys: list[Year]) -> tuple[str, str]:
    rel = f"{COLL}/{era['id']}/catalog.json"
    readme = "\n".join([
        f"# {era['title']}",
        "",
        nav_line(rel),
        "",
        era["method"],
        "",
        "| Year | Item | NASS release date |",
        "|---|---|---|",
        *[f"| {y.year} | [{y.id}]({browser(f'{y.dir}/{y.id}.json')}) | "
          f"{y.state['source'].get('released') or 'not stated'} |" for y in ys],
        "",
        "The collection README ([../README.md](../README.md)) has the class table, accuracy and "
        "license. The agent guide is [AGENTS.md](AGENTS.md).",
    ])
    if era["id"] == "classified-30m":
        agents_body = [
            "These zips carried an ERDAS `.aux` with the attribute table (Histogram, "
            "Class_Names) and a metadata page (`metadata-html` asset): through 2021 the same "
            "generic page every year, in 2022 a page for that year. 2023 has per-year FGDC "
            "and ISO 19115 files.",
            "NASS recoded the archive through 2013 in 2014 (code 176 Grass/Pasture replaced "
            "62, 171 and 181), so codes are comparable across these years, with one "
            "exception: " + legacy_note(ys, None, "pixels")[0].lower()
            + legacy_note(ys, None, "pixels")[1:],
        ]
    else:
        agents_body = [
            "These are NASS's nearest-neighbour resamplings of its 10 m map, not a 30 m "
            "classification. A change between 2023 and 2024 can be a change of method: compare "
            "with care, and prefer aggregates over field-edge pixels.",
            "The attribute table comes in a different column order (Class_Names, Opacity, "
            "Histogram); tools/convert.py looks the column up by name.",
        ]
    agents = "\n".join([
        f"# {era['title']}: agent guide",
        "",
        f"Items `cdl-{ys[0].year}` to `cdl-{ys[-1].year}`. Read them through the collection's "
        "`items.parquet` (see [../AGENTS.md](../AGENTS.md)); this subcatalog only groups them.",
        "",
        *[f"- {line}" for line in agents_body],
    ])
    return readme, agents


def era_catalog(era: dict, ys: list[Year]) -> dict:
    return {
        "type": "Catalog",
        "stac_version": "1.1.0",
        "stac_extensions": [PORTOLAN_SCHEMA],
        "id": era["id"],
        "title": era["title"],
        "description": (f"{era['method']} Items {ys[0].year} to {ys[-1].year}. Read the "
                        "[agent guide](AGENTS.md)."),
        "updated": max(y.updated for y in ys),
        "links": [
            {"rel": "root", "href": "../../catalog.json", "type": "application/json",
             "title": "USDA NASS Cropland Data Layer"},
            {"rel": "parent", "href": "../collection.json", "type": "application/json",
             "title": "Cropland Data Layer, 30 m, annual"},
            *doc_links("Subcatalog README", "Subcatalog agent guide"),
            *[{"rel": "item", "href": f"./{y.id}/{y.id}.json", "type": "application/geo+json",
               "title": y.title} for y in ys],
            *nav_links(f"{COLL}/{era['id']}/catalog.json"),
        ],
    }


def root_catalog(years: list[Year]) -> dict:
    return {
        "type": "Catalog",
        "stac_version": "1.1.0",
        "stac_extensions": [PORTOLAN_SCHEMA],
        "id": "usda-cdl",
        "title": "USDA NASS Cropland Data Layer",
        "description": (
            "A Portolan mirror of the USDA National Agricultural Statistics Service's "
            f"[Cropland Data Layer]({FAQ}), the annual crop-specific land cover map of the "
            f"conterminous United States: every national 30 m year from {years[0].year} to "
            f"{years[-1].year} as cloud-optimized GeoTIFFs with NASS's class codes and colours. "
            "Read the [agent guide](AGENTS.md) before you query."),
        "updated": max(y.updated for y in years),
        "links": [
            {"rel": "root", "href": "./catalog.json", "type": "application/json",
             "title": "USDA NASS Cropland Data Layer"},
            {"rel": "self", "href": f"{PUBLIC}/catalog.json", "type": "application/json"},
            *doc_links("Catalog README", "Catalog agent guide"),
            {"rel": "icon", "href": "./_assets/icon.png", "type": "image/png",
             "title": "Catalog icon: NASS class colours (corn, soybeans, winter wheat, "
                      "cotton), not a USDA logo"},
            {"rel": "child", "href": f"./{COLL}/collection.json", "type": "application/json",
             "title": "Cropland Data Layer, 30 m, annual"},
            *nav_links("catalog.json"),
        ],
    }


def root_readme(years: list[Year]) -> str:
    return "\n".join([
        "# USDA NASS Cropland Data Layer",
        "",
        nav_line("catalog.json"),
        "",
        f"The [Cropland Data Layer]({FAQ}) is the USDA National Agricultural Statistics "
        "Service's yearly map of crops and land cover across the conterminous United States, "
        "made from satellite imagery and trained on farmers' reports to the Farm Service "
        "Agency. NASS's FAQ: \"The program began in 1997 with limited coverage and in 2008 "
        "forward expanded coverage to the entire Continental United States.\" This catalog "
        "mirrors every national 30 m year as cloud-optimized GeoTIFFs that any GDAL, rasterio "
        "or browser client can read by range, which NASS's zipped downloads cannot be.",
        "",
        "| Collection | Contents | Docs |",
        "|---|---|---|",
        f"| [Cropland Data Layer, 30 m, annual]({browser(f'{COLL}/collection.json')}) | "
        f"{len(years)} yearly items, {years[0].year} to {years[-1].year} | "
        f"[README]({COLL}/README.md) · [AGENTS]({COLL}/AGENTS.md) |",
        "",
        "Public domain, from NASS. The collection README has the class dictionary, NASS's "
        "accuracy statements and caveats, and the citation. The agent guide is "
        "[AGENTS.md](AGENTS.md).",
        "",
        f"The mirror is maintained in [{REPO.removeprefix('https://github.com/')}]({REPO}), "
        "which checks NASS's release page every week and adds each new year. Contact: "
        f"{CONTACT}.",
    ])


def root_agents(years: list[Year]) -> str:
    return "\n".join([
        "# USDA NASS Cropland Data Layer: agent guide",
        "",
        "One collection, `cdl-30m`: a national COG of NASS class codes per year. Start with "
        f"its index, `{PUBLIC}/{COLL}/items.parquet` (stac-geoparquet, one row per year), and "
        f"its guide, [{COLL}/AGENTS.md]({COLL}/AGENTS.md), which has a county acreage recipe.",
        "",
        "- Raster, not vector: there are no columns to join. Join by location: reproject your "
        "polygons to EPSG:5070 and read the window they cover.",
        "- Class codes mean the same in every year (NASS standardizes them); the dictionary is "
        "`item_assets.data.classification:classes` in the collection.",
        "- Pixel counts are biased low against NASS's official acreage; NASS says so. Do not "
        "present them as estimates.",
        "- The 2024 and later 30 m files are resampled from NASS's 10 m map; the 10 m files "
        "are not in this catalog.",
    ])


# ---------------------------------------------------------------- build

def load_years() -> list[Year]:
    years = [Year(json.loads(p.read_text())) for p in sorted(STATE.glob("cdl-*.json"))]
    if not years:
        raise SystemExit("no state/cdl-*.json: run tools/convert.py first")
    for y in years:
        for key in ("overviews", "footprint"):
            if not y.state.get(key):
                raise SystemExit(f"{y.id}: no {key} in its state; run tools/make_overview.py")
    for y in years:
        t = y.state["cog"]["transform"]
        if t[2] % 30 != 15 or t[5] % 30 != 15:
            raise SystemExit(f"{y.id}: grid origin {t[2]}, {t[5]} is off the 15 m lattice the "
                             "docs describe")
    changes = name_changes(years)
    if changes:
        raise SystemExit("NASS class names differ between years; review before publishing: "
                         + "; ".join(changes))
    return years


def link_data(years: list[Year], data: Path) -> None:
    """Hard-link (or copy, across filesystems) each year's hosted files into
    its item directory, after checking their size against the state."""
    for y in years:
        for rel, rec in y.files():
            src = data / str(y.year) / rel
            dst = CATALOG / y.dir / rel
            if not src.exists():
                continue
            if src.stat().st_size != rec["size"]:
                raise SystemExit(f"{src} is {src.stat().st_size} bytes, the state says "
                                 f"{rec['size']}")
            if dst.exists() and os.path.samefile(src, dst):
                continue
            dst.parent.mkdir(parents=True, exist_ok=True)
            dst.unlink(missing_ok=True)
            try:
                os.link(src, dst)
            except OSError:
                shutil.copy2(src, dst)


def write_items_parquet(items: list[dict], out: Path) -> None:
    import rustac

    absolute = []
    for item, rel_dir in items:
        item = json.loads(json.dumps(item))
        base = f"{PUBLIC}/{rel_dir}/"
        # A parquet row has no folder of its own: every href must be absolute.
        for obj in [*item["assets"].values(), *item["links"]]:
            obj["href"] = urljoin(base, obj["href"])
        absolute.append(item)
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "items.parquet"
        rustac.write_sync(str(path), absolute)
        out.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, out)


def build(data: Path | None) -> list[Year]:
    years = load_years()
    import hashlib
    if data:
        link_data(years, data)
    coll_dir = CATALOG / COLL
    latest = years[-1]
    dump(coll_dir / "styles" / "classes.json", style_for(latest, crops=False))
    dump(coll_dir / "styles" / "crops.json", style_for(latest, crops=True))
    items = []
    for y in years:
        item = item_for(y)
        dump(CATALOG / y.dir / f"{y.id}.json", item)
        items.append((item, y.dir))
    for era in ERAS:
        ys = [y for y in years if y.era is era]
        if not ys:
            continue
        edir = coll_dir / era["id"]
        dump(edir / "catalog.json", era_catalog(era, ys))
        readme, agents = era_docs(era, ys)
        write_text(edir / "README.md", readme)
        write_text(edir / "AGENTS.md", agents)
    write_items_parquet(items, coll_dir / "items.parquet")
    coll = collection_for(years, coll_dir / "thumbnail.png")
    pq = (coll_dir / "items.parquet").read_bytes()
    coll["assets"]["items"]["file:size"] = len(pq)
    coll["assets"]["items"]["file:checksum"] = "1220" + hashlib.sha256(pq).hexdigest()
    dump(coll_dir / "collection.json", coll)
    story = None
    story_path = ROOT / "tools" / "story_county.json"
    if story_path.exists():
        story = json.loads(story_path.read_text())
    write_text(coll_dir / "README.md", collection_readme(years, story))
    write_text(coll_dir / "AGENTS.md", collection_agents(years))
    dump(CATALOG / "catalog.json", root_catalog(years))
    write_text(CATALOG / "README.md", root_readme(years))
    write_text(CATALOG / "AGENTS.md", root_agents(years))
    return years


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--data", type=Path, default=None,
                    help="directory tools/convert.py wrote (<year>/...); its files are "
                         "linked into the tree for publishing")
    args = ap.parse_args()
    years = build(args.data)
    print(f"built {len(years)} items, {years[0].year} to {years[-1].year}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
