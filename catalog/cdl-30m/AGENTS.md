# Cropland Data Layer, 30 m: agent guide

One item per year. Each item's `data` asset is a national COG of NASS class codes. The human README, with the class table and NASS's caveats, is [README.md](README.md).

## Find a year's file

Query the item index instead of crawling item JSON. One row per year:

```sql
SELECT id, "cdl:year" AS year, "cdl:production" AS production,
       assets.data.href AS cog, assets.data."file:size" AS bytes
FROM read_parquet('https://data.source.coop/portolan-mirrors/usda-cdl/cdl-30m/items.parquet')
ORDER BY year;
```

The hrefs are absolute HTTPS URLs on data.source.coop, which serves byte ranges and CORS. No credentials are needed.

## Reading the rasters

- CRS: EPSG:5070 (NAD83 / Conus Albers), an equal-area projection, so every pixel is 900 m2 (0.2224 acres). Reproject your geometry to EPSG:5070 rather than the raster to lon/lat: warping a class map resamples it.
- Values are NASS codes (uint8). 0 is Background, outside CONUS, and is the nodata value. The code list is `item_assets.data.classification:classes` in collection.json and in each item's data asset (only the codes that year's table names).
- Grids can differ by year in shape and origin (2008-2024: 96,523 x 153,811 pixels; 2025: 105,432 x 160,171 pixels) but share one 30 m lattice. Compute windows per year from that item's `proj:transform`; do not reuse a pixel window across years without it.
- The `overview` and `overview-crops` assets are RGBA pictures in Web Mercator. Never count their pixels.
- A national year is about 15 to 17 billion pixels: window to your area. The COG's internal overviews are mode-resampled class codes, so a decimated read (`out_shape=`) keeps codes valid.

## Recipe: crop acres in a county

Corn (code 1) in Story County, Iowa, 2023, against NASS's published county estimate. DuckDB finds the file; rasterio reads only the county's window:

```python
import duckdb, json, urllib.request
import numpy as np, rasterio
from rasterio.features import geometry_mask
from rasterio.warp import transform_geom
from rasterio.windows import from_bounds

# The 2023 item's COG, from the item index.
href = duckdb.execute("""
    SELECT assets.data.href FROM read_parquet('https://data.source.coop/portolan-mirrors/usda-cdl/cdl-30m/items.parquet')
    WHERE id = 'cdl-2023'
""").fetchone()[0]

# Story County, Iowa (GEOID 19169) from the Census Bureau's TIGERweb service.
county = json.load(urllib.request.urlopen("https://tigerweb.geo.census.gov/arcgis/rest/services/TIGERweb/State_County/MapServer/1/query?where=GEOID%3D%2719169%27&outFields=NAME&outSR=4326&f=geojson"))["features"][0]["geometry"]
shape = transform_geom("EPSG:4326", "EPSG:5070", county)

with rasterio.open(href) as src:
    xs = [x for ring in shape["coordinates"] for x, _ in ring]
    ys = [y for ring in shape["coordinates"] for _, y in ring]
    win = from_bounds(min(xs), min(ys), max(xs), max(ys), src.transform).round_offsets().round_lengths()
    codes = src.read(1, window=win)
    inside = geometry_mask([shape], codes.shape, src.window_transform(win), invert=True)

corn_pixels = int(((codes == 1) & inside).sum())
acres = corn_pixels * 900 / 4046.8564224
print(f"corn pixels: {corn_pixels:,}  acres: {acres:,.0f}")
print(f"NASS planted (all purposes) 152,500 acres: {acres / 152500 - 1:+.1%}")
```

To change the crop, use its code (5 Soybeans, 24 Winter Wheat, 2 Cotton). Double crops with corn (225, 226, 228, 237, 241) are separate codes; add them when you want every corn field. NASS calls pixel counts "raw numbers needing bias correction"; NASS's official county estimates are in its Quick Stats database.

## Recipe: change between two years

Pixel-aligned comparison needs the offset between the two grids:

```python
import rasterio
from rasterio.windows import from_bounds

base = 'https://data.source.coop/portolan-mirrors/usda-cdl/cdl-30m'
bounds = (100005, 1950015, 130005, 1980015)   # EPSG:5070 metres, on the lattice
grids = {}
for year, era in ((2024, 'resampled-from-10m'), (2025, 'resampled-from-10m')):
    with rasterio.open(f'{base}/{era}/cdl-{year}/{year}_30m_cdls.tif') as src:
        win = from_bounds(*bounds, src.transform).round_offsets().round_lengths()
        grids[year] = src.read(1, window=win)
a, b = grids[2024], grids[2025]
print('corn to soybeans:', int(((a == 1) & (b == 5)).sum()), 'pixels')
print('soybeans to corn:', int(((a == 5) & (b == 1)).sum()), 'pixels')
```

Pixel corners sit at odd multiples of 15 m in every year, so bounds chosen on that lattice give both years a window over exactly the same pixels.

## Provenance and freshness

Converted from NASS's zips ([release page](https://www.nass.usda.gov/Research_and_Science/Cropland/Release/index.php)); each item records the zip's size, `Last-Modified` (`cdl:source_updated`) and sha256, and NASS's stated release date (`cdl:released`). A scheduled job adds each new year; see the [repository](https://github.com/portolan-mirrors/usda-cdl). Related: NASS's [CroplandCROS](https://croplandcros.scinet.usda.gov/) for statistics and clipping, and an [Icechunk store](https://source.coop/chill/usda-cropland-data-layer) of the same data with a year dimension (another publisher's).
