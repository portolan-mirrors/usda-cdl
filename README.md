# USDA NASS Cropland Data Layer: Portolan mirror

The build tools and the tracked metadata of a [Portolan](https://www.portolan-sdi.org/)
catalog of the USDA National Agricultural Statistics Service's
[Cropland Data Layer](https://www.nass.usda.gov/Research_and_Science/Cropland/sarsfaqs2.php)
(CDL): the national 30 m crop-specific land cover map of the conterminous
United States, one cloud-optimized GeoTIFF per year from 2008.

- Published catalog: <https://data.source.coop/portolan-mirrors/usda-cdl/catalog.json>
  ([data browser](https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/usda-cdl/catalog.json),
  [Source Cooperative](https://source.coop/portolan-mirrors/usda-cdl))
- Source: NASS's [release page](https://www.nass.usda.gov/Research_and_Science/Cropland/Release/index.php)
- Tracking issue: [portolan-data#117](https://github.com/portolan-sdi/portolan-data/issues/117)
- Contact: nissim@radiant.earth

## What it publishes

One collection, `cdl-30m`, with one STAC item per year, grouped by NASS's
production method (classified at 30 m through 2023, resampled from the 10 m
CDL from 2024). Each item has:

- the year's COG: NASS's class codes and colour table, DEFLATE, 512 px blocks,
  mode-resampled overviews, nodata 0, EPSG:5070. Every pixel is compared with
  NASS's GeoTIFF after conversion;
- NASS's attribute table (class names, histogram) as a GDAL `.aux.xml` sidecar;
- two Web Mercator RGBA overviews (all classes; crop classes only);
- NASS's metadata documents from the zip, and the zip itself linked in place.

The collection has `items.parquet` (stac-geoparquet), the class dictionary in
`classification:classes`, two MapLibre styles and a thumbnail.

NASS serves each year only as a zip whose GeoTIFF is a deflated member, which
no client can read by range, and NASS publishes no COG or STAC. So this mirror
hosts converted copies rather than linking NASS's files. The 10 m CDL (2024
on), the confidence, cultivated and crop frequency layers, and the Hawaii CDL
are out of scope. An [Icechunk Zarr copy](https://source.coop/chill/usda-cropland-data-layer)
of the same years, by another publisher, is linked as related.

## Build

Prerequisites: Python 3.12, [uv](https://docs.astral.sh/uv/), GDAL's
command-line tools (`apt install gdal-bin`), and Node.js 22.12.0 or newer for
the STAC validator.

```bash
uv venv -p 3.12 .venv
uv pip install -p .venv -r requirements.txt 'rashid>=0.5.2,<0.6.0'
npm install --global stac-node-validator@2.0.0
source .venv/bin/activate
python tools/convert.py 2008 2009 --work /scratch/cdl --out work/cogs
python tools/make_overview.py 2008 2009 --cogs work/cogs
python tools/make_thumbnail.py work/cogs/<newest year>/overview.tif
python tools/build_catalog.py --data work/cogs
CI_LIGHT=1 python tests/run_all.py
DOCS_BASE=catalog python tests/test_doc_queries.py
```

Without `--data`, the build rewrites only the metadata, from `state/`.
`state/` describes every year, so a machine that converted only some years
gates with `CI_LIGHT=1`, which skips the link check of the git-ignored data
files (COGs, overviews, sidecars, NASS documents). Without it, the link check
needs every year's files under `work/cogs`.

| Tool | Does |
|---|---|
| `tools/upstream.py` | Reads NASS's release page and HEADs each year's zip |
| `tools/convert.py` | Downloads a year, writes the COG, compares every pixel, writes `state/cdl-<year>.json` |
| `tools/make_overview.py` | Builds a year's two web overviews and its data footprint |
| `tools/make_thumbnail.py` | Renders the collection thumbnail (the Corn Belt over Esri World Light Gray) |
| `tools/icon.py` | Draws the catalog icon from NASS's crop colours (not a USDA logo) |
| `tools/build_catalog.py` | Writes every STAC object, index, README, agent guide and style |
| `tools/story_county.py` | Runs the documented acreage recipe and records its output for the README |
| `tools/sync.py` | Finds the years NASS added or reissued and runs `convert.py`, `make_overview.py`, `make_thumbnail.py` (when the newest year is due) and `build_catalog.py` for them |
| `tools/preflight.py` | Refuses a publish of an incomplete tree or of files that do not match their metadata |
| `tools/publish.py` | Uploads the catalog: data, then metadata, then the root |
| `tools/compare_published.py` | Compares the publication with main, or detects a bucket ahead of git |

## Publishing

`tools/publish.py` publishes `catalog/` and nothing else. `tools/build_catalog.py
--data work/cogs` links each year's COG, sidecar, overviews and NASS documents
into its item directory (git ignores them), so they upload with the metadata.
Uploads go in four phases, each only after the one before succeeded: data;
item JSON and the other leaf documents; the indexes that point at them
(`items.parquet`, the collection and subcatalog JSON); the root catalog.
Change detection compares sizes and MD5s with the bucket listing, except for
files of 64 MB or more (every COG), which upload in parts and are compared by
size only: after rebuilding a COG to the same size, publish with `--force`.
Nothing is ever deleted.

From the VM, through the data.source.coop gateway:

```bash
eval "$(~/.cargo/bin/source-coop creds --format env)"
env -u AWS_PROFILE .venv/bin/python tools/publish.py --via-proxy            # dry run
env -u AWS_PROFILE .venv/bin/python tools/publish.py --via-proxy --confirm
```

In CI, `.github/workflows/publish.yml` publishes main after every push with the
org's OIDC role (`arn:aws:iam::939788573396:role/source-coop-portolan-mirrors`).
The repository stores no secret.

## How this mirror stays current

NASS releases one CDL a year. Its FAQ dates every release from 2011 on, all
between January 26 and February 27 of the following year. `.github/workflows/sync.yml`
runs every Monday with no agent or person in the loop:

1. It reads NASS's release page and sends one HEAD request per year's zip.
2. A year that has no `state/` file is new. A year whose zip size changed was
   reissued. Only these years are rebuilt. A changed `Last-Modified` with the
   same size is only reported: NASS's site moved in October 2026 and rewrote
   every date without changing the files.
3. For each due year the runner downloads the zip, converts it, compares every
   pixel, and builds the overviews. If the newest year changed, it renders the
   thumbnail again. Then it regenerates the tree.
4. The job gates the tree with the CI tests and publishes it: the new year's
   files first, the root catalog last. A second job commits `state/` and the
   tracked metadata. A third checks the publication against main and runs the
   documented queries. A fourth opens an issue when something fails, and a
   notice when a year was published.

Most weeks nothing is due, and the job stops after about 19 requests.

**Runner capacity.** One year needs the zip (up to 2.1 GB) and the extracted
GeoTIFF (up to 3.4 GB) on disk, then the GeoTIFF and the COG (about 1.8 GB):
`tools/sync.py` deletes the zip before it converts. A dry run of the sync
for 2025 on a GitHub-hosted `ubuntu-24.04` runner (4 CPUs, 16 GB of memory,
84 GB of free disk; run 51738935082 on 2026-12-25) took 8 min for the year:
download 223 s, COG 160 s, pixel check 30 s, overviews 51 s. On this
repository's build VM, limited to 4 threads, the conversion of 2010 used
1.7 GB of memory. So the sync converts in CI. The workflows are pinned to
`ubuntu-24.04`: its GDAL 3.8 made the published COGs, and on `ubuntu-26.04`
(GDAL 3.12) the same dry run found no attribute table in NASS's GeoTIFF. Before converting anything, `tools/sync.py` checks the free
disk for all due years at once: 10 GB of scratch for converting, plus 2.5 GB
for each due year's COG and overviews (12.5 GB for one year when both share
a filesystem). With less, it converts nothing and the workflow opens a
"Manual rebuild needed" issue. To rebuild a year by hand on a larger machine:

```bash
python tools/sync.py --year 2026 --work /scratch/cdl
CI_LIGHT=1 python tests/run_all.py
eval "$(~/.cargo/bin/source-coop creds --format env)"
env -u AWS_PROFILE python tools/publish.py --via-proxy --confirm
git add state catalog && git commit -m "chore(sync): add the NASS Cropland Data Layer for 2026"
git push origin main
```

Push right after the publish: until `state/` on main has the year, the bucket
is ahead of main, `publish.yml` refuses to publish, and the next sync treats
the year as new again.

If NASS reissues 2023, the collection README's quote of the Story County
recipe goes stale, and the docs check fails until it matches. After the
reissued year is published, run `python tools/story_county.py` (it reads the
published COG), then `python tools/build_catalog.py`, then commit
`tools/story_county.json` and `catalog/` and push.

GitHub disables a scheduled workflow after 60 days without repository
activity, and NASS is quiet for most of the year. Check the Actions tab each
February, and re-enable the schedule if GitHub disabled it.

## License

The code in this repository is under the [LICENSE](LICENSE). The data is
NASS's: "The USDA NASS Cropland Data Layer is considered public domain and
free to redistribute" ([NASS metadata](https://www.nass.usda.gov/Research_and_Science/Cropland/metadata/metadata_CDL25_FGDC-STD-001-1998.htm)).
