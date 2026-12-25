# USDA NASS Cropland Data Layer: agent guide

One collection, `cdl-30m`: a national COG of NASS class codes per year. Start with its index, `https://data.source.coop/portolan-mirrors/usda-cdl/cdl-30m/items.parquet` (stac-geoparquet, one row per year), and its guide, [cdl-30m/AGENTS.md](cdl-30m/AGENTS.md), which has a county acreage recipe.

- Raster, not vector: there are no columns to join. Join by location: reproject your polygons to EPSG:5070 and read the window they cover.
- Class codes mean the same in every year (NASS standardizes them); the dictionary is `item_assets.data.classification:classes` in the collection.
- Pixel counts are biased low against NASS's official acreage; NASS says so. Do not present them as estimates.
- The 2024 and later 30 m files are resampled from NASS's 10 m map; the 10 m files are not in this catalog.
