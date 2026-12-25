# Cropland Data Layer, 30 m, annual

[Open in data browser](https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/usda-cdl/cdl-30m/collection.json) · [Source repository](https://github.com/portolan-mirrors/usda-cdl) · [Report a problem](https://github.com/portolan-mirrors/usda-cdl/issues) · [Hosting repository](https://source.coop/portolan-mirrors/usda-cdl)

The [Cropland Data Layer](https://www.nass.usda.gov/Research_and_Science/Cropland/sarsfaqs2.php) (CDL) is the USDA National Agricultural Statistics Service's map of what was grown where in the conterminous United States, one map per growing season. NASS states its purpose: "to use satellite imagery to (1) provide supplemental acreage estimates to the Agricultural Statistics Board for the state's major commodities and (2) produce digital, crop-specific, categorized geo-referenced output products." NASS trains the crop classes on farmers' reports to the Farm Service Agency (the Common Land Unit program) and the non-crop classes on the USGS National Land Cover Database, and adds that "in no case are farmer reported data revealed or derivable from the public use Cropland Data Layer."

This collection holds 18 items, one per year from 2008 to 2025, each a national 30 m cloud-optimized GeoTIFF converted from NASS's download. The agent guide is [AGENTS.md](AGENTS.md).

<!--
SELECT y FROM range(2008, 2026) t(y)
WHERE y NOT IN (SELECT "cdl:year" FROM read_parquet('https://data.source.coop/portolan-mirrors/usda-cdl/cdl-30m/items.parquet'))
UNION ALL
SELECT "cdl:year" FROM read_parquet('https://data.source.coop/portolan-mirrors/usda-cdl/cdl-30m/items.parquet')
GROUP BY 1 HAVING count(*) > 1 OR min("cdl:year") NOT BETWEEN 2008 AND 2025
UNION ALL
SELECT "cdl:year" FROM read_parquet('https://data.source.coop/portolan-mirrors/usda-cdl/cdl-30m/items.parquet')
WHERE ("cdl:year" >= 2024) <> ("cdl:production" = 'resampled-from-10m')
-->

## What is in each item

| Asset | What it is |
|---|---|
| `data` | The class codes: one uint8 band, NASS's colour table embedded, nodata 0, EPSG:5070, 30 m |
| `attributes` | NASS's attribute table (class names, pixel histogram) as a GDAL `.aux.xml` sidecar |
| `overview`, `overview-crops` | Web Mercator RGBA pictures for maps: all classes, and crop classes only |
| `source` | NASS's zip, linked in place on the release page |
| `metadata-html`, `fgdc-html`, `fgdc-xml`, `iso-19115`, `readme` | NASS's metadata from the zip, copied unchanged (which ones depends on the year) |

The items sit in two subcatalogs, by NASS's production method:

- [2008 to 2023: classified at 30 m](https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/usda-cdl/cdl-30m/classified-30m/catalog.json): NASS classified these years at 30 m. Its FAQ: "The 2008 to 2023 CDLs have a spatial resolution of 30-meters." Each zip holds the GeoTIFF NASS produced, PackBits-compressed, with external `.ovr` pyramids.
- [2024 onward: resampled from the 10 m CDL](https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/usda-cdl/cdl-30m/resampled-from-10m/catalog.json): From 2024 NASS classifies at 10 m with a random forest in Google Earth Engine. The 30 m files are, in the words of the ReadMe in each zip, "a nearest neighbor resampling of the official 10-meter CDL", offered "to maintain consistency with historical CDL data". The 10 m files are not in this mirror.

| Year | Production | NASS release date | COG size | Grid (rows x columns) |
|---|---|---|---:|---|
| [2008](https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/usda-cdl/cdl-30m/classified-30m/cdl-2008/cdl-2008.json) | classified at 30 m | not stated | 1.72 GB | 96,523 x 153,811 |
| [2009](https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/usda-cdl/cdl-30m/classified-30m/cdl-2009/cdl-2009.json) | classified at 30 m | not stated | 1.73 GB | 96,523 x 153,811 |
| [2010](https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/usda-cdl/cdl-30m/classified-30m/cdl-2010/cdl-2010.json) | classified at 30 m | not stated | 1.74 GB | 96,523 x 153,811 |
| [2011](https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/usda-cdl/cdl-30m/classified-30m/cdl-2011/cdl-2011.json) | classified at 30 m | 2012-01-31 | 1.73 GB | 96,523 x 153,811 |
| [2012](https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/usda-cdl/cdl-30m/classified-30m/cdl-2012/cdl-2012.json) | classified at 30 m | 2013-01-31 | 1.70 GB | 96,523 x 153,811 |
| [2013](https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/usda-cdl/cdl-30m/classified-30m/cdl-2013/cdl-2013.json) | classified at 30 m | 2014-01-31 | 1.71 GB | 96,523 x 153,811 |
| [2014](https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/usda-cdl/cdl-30m/classified-30m/cdl-2014/cdl-2014.json) | classified at 30 m | 2015-02-02 | 1.75 GB | 96,523 x 153,811 |
| [2015](https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/usda-cdl/cdl-30m/classified-30m/cdl-2015/cdl-2015.json) | classified at 30 m | 2016-02-12 | 1.70 GB | 96,523 x 153,811 |
| [2016](https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/usda-cdl/cdl-30m/classified-30m/cdl-2016/cdl-2016.json) | classified at 30 m | 2017-02-03 | 1.70 GB | 96,523 x 153,811 |
| [2017](https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/usda-cdl/cdl-30m/classified-30m/cdl-2017/cdl-2017.json) | classified at 30 m | 2018-01-26 | 1.69 GB | 96,523 x 153,811 |
| [2018](https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/usda-cdl/cdl-30m/classified-30m/cdl-2018/cdl-2018.json) | classified at 30 m | 2019-02-15 | 1.75 GB | 96,523 x 153,811 |
| [2019](https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/usda-cdl/cdl-30m/classified-30m/cdl-2019/cdl-2019.json) | classified at 30 m | 2020-02-05 | 1.83 GB | 96,523 x 153,811 |
| [2020](https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/usda-cdl/cdl-30m/classified-30m/cdl-2020/cdl-2020.json) | classified at 30 m | 2021-02-01 | 1.86 GB | 96,523 x 153,811 |
| [2021](https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/usda-cdl/cdl-30m/classified-30m/cdl-2021/cdl-2021.json) | classified at 30 m | 2022-02-14 | 1.87 GB | 96,523 x 153,811 |
| [2022](https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/usda-cdl/cdl-30m/classified-30m/cdl-2022/cdl-2022.json) | classified at 30 m | 2023-01-30 | 1.89 GB | 96,523 x 153,811 |
| [2023](https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/usda-cdl/cdl-30m/classified-30m/cdl-2023/cdl-2023.json) | classified at 30 m | 2024-01-31 | 1.89 GB | 96,523 x 153,811 |
| [2024](https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/usda-cdl/cdl-30m/resampled-from-10m/cdl-2024/cdl-2024.json) | resampled from the 10 m CDL | 2025-02-27 | 1.54 GB | 96,523 x 153,811 |
| [2025](https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/usda-cdl/cdl-30m/resampled-from-10m/cdl-2025/cdl-2025.json) | resampled from the 10 m CDL | 2026-02-27 | 1.77 GB | 105,432 x 160,171 |

The grids are not all the same (2008-2024: 96,523 x 153,811 pixels; 2025: 105,432 x 160,171 pixels). Every grid has 30 m pixels on the same lattice (corners at odd multiples of 15 m in EPSG:5070), so a pixel of one year lines up with the same pixel of every other; each item's `proj:transform` has its grid.

<!--
SELECT id FROM read_parquet('https://data.source.coop/portolan-mirrors/usda-cdl/cdl-30m/items.parquet')
WHERE "proj:transform"[1] <> 30 OR "proj:transform"[5] <> -30
   OR abs("proj:transform"[3]) % 30 <> 15 OR abs("proj:transform"[6]) % 30 <> 15
-->

## Quickstart

Count the corn pixels of Story County, Iowa, in 2023, and compare them with NASS's county estimate ([2023 Corn County Estimates, Iowa](https://www.nass.usda.gov/sites/default/files/Statistics_by_State/Iowa/Publications/County_Estimates/2024/IA-CtyEst-Corn-02-24.pdf): 152,500 acres planted for all purposes). It reads only the county's window of the COG.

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

It printed, on 2026-12-25:

```text
corn pixels: 673,188  acres: 149,714
NASS planted (all purposes) 152,500 acres: -1.8%
```

One county and one year say little about others. NASS's FAQ: "Pixel counting is usually downward biased when compared to the official estimates." Treat a count as a raw number, not an estimate.

## Classes

The class dictionary below is NASS's: codes and names from the attribute table in each year's GeoTIFF, colours from its embedded colour table, groups from the "cross reference list of the categorization codes" in [NASS's metadata](https://www.nass.usda.gov/Research_and_Science/Cropland/metadata/metadata_CDL25_FGDC-STD-001-1998.htm). NASS also publishes it as a spreadsheet ([cdl_codes_names.xlsx](https://www.nass.usda.gov/sites/default/files/Research_and_Science/Cropland/docs/cdl_codes_names.xlsx)). NASS's FAQ: "All category codes, class names and legend colors are standardized and consistent for all states and all years of the Cropland Data Layer Program." Codes and names are. Colours are not identical: 109 of 135 codes have a colour in some year that differs from the newest year's, almost always by a few levels; black (`#000000`) in some years: code 215 in 2008-2017; code 228 in 2008-2018; codes 243, 244, 245, 246, 247, 248, 249, 250 in 2008; another colour outright: code 254 in 2008. The table shows the newest year's colours; each item's `classification:classes` has its own year's exact colours. Codes with no name in any year are not listed. "Years present" counts years with at least one pixel of the class.

| Code | Class | NASS group | Colour | Years present |
|---:|---|---|---|---|
| 0 | Background | NO DATA, BACKGROUND | `#000000` | every year (outside CONUS) |
| 1 | Corn | CROPS | `#FFD200` | 2008-2025 |
| 2 | Cotton | CROPS | `#FF2525` | 2008-2025 |
| 3 | Rice | CROPS | `#00A8E3` | 2008-2025 |
| 4 | Sorghum | CROPS | `#FF9E0A` | 2008-2025 |
| 5 | Soybeans | CROPS | `#256F00` | 2008-2025 |
| 6 | Sunflower | CROPS | `#FFFF00` | 2008-2025 |
| 10 | Peanuts | CROPS | `#6FA400` | 2008-2025 |
| 11 | Tobacco | CROPS | `#00AE4A` | 2008-2025 |
| 12 | Sweet Corn | CROPS | `#DDA40A` | 2008-2025 |
| 13 | Pop or Orn Corn | CROPS | `#DDA40A` | 2008-2025 |
| 14 | Mint | CROPS | `#7DD2FF` | 2008-2025 |
| 21 | Barley | CROPS | `#E1007B` | 2008-2025 |
| 22 | Durum Wheat | CROPS | `#886153` | 2008-2025 |
| 23 | Spring Wheat | CROPS | `#D7B56B` | 2008-2025 |
| 24 | Winter Wheat | CROPS | `#A46F00` | 2008-2025 |
| 25 | Other Small Grains | CROPS | `#D59EBB` | 2008-2025 |
| 26 | Dbl Crop WinWht/Soybeans | CROPS | `#6F6F00` | 2008-2025 |
| 27 | Rye | CROPS | `#AC007B` | 2008-2025 |
| 28 | Oats | CROPS | `#9F5888` | 2008-2025 |
| 29 | Millet | CROPS | `#6F0048` | 2008-2025 |
| 30 | Speltz | CROPS | `#D59EBB` | 2008-2025 |
| 31 | Canola | CROPS | `#D1FF00` | 2008-2025 |
| 32 | Flaxseed | CROPS | `#7D99FF` | 2008-2025 |
| 33 | Safflower | CROPS | `#D5D500` | 2008-2025 |
| 34 | Rape Seed | CROPS | `#D1FF00` | 2008-2025 |
| 35 | Mustard | CROPS | `#00AE4A` | 2008-2025 |
| 36 | Alfalfa | CROPS | `#FFA4E1` | 2008-2025 |
| 37 | Other Hay/Non Alfalfa | CROPS | `#A4F18B` | 2008-2025 |
| 38 | Camelina | CROPS | `#00AE4A` | 2008-2025 |
| 39 | Buckwheat | CROPS | `#D59EBB` | 16 of 18 |
| 41 | Sugarbeets | CROPS | `#A800E3` | 2008-2025 |
| 42 | Dry Beans | CROPS | `#A40000` | 2008-2025 |
| 43 | Potatoes | CROPS | `#6F2500` | 2008-2025 |
| 44 | Other Crops | CROPS | `#00AE4A` | 2008-2025 |
| 45 | Sugarcane | CROPS | `#B07DFF` | 2008-2025 |
| 46 | Sweet Potatoes | CROPS | `#6F2500` | 2008-2025 |
| 47 | Misc Vegs & Fruits | CROPS | `#FF6666` | 2008-2025 |
| 48 | Watermelons | CROPS | `#FF6666` | 2008-2025 |
| 49 | Onions | CROPS | `#FFCC66` | 2008-2025 |
| 50 | Cucumbers | CROPS | `#FF6666` | 2008-2025 |
| 51 | Chick Peas | CROPS | `#00AE4A` | 12 of 18 |
| 52 | Lentils | CROPS | `#00DDAE` | 2008-2025 |
| 53 | Peas | CROPS | `#53FF00` | 2008-2025 |
| 54 | Tomatoes | CROPS | `#F1A277` | 2008-2025 |
| 55 | Caneberries | CROPS | `#FF6666` | 2008-2025 |
| 56 | Hops | CROPS | `#00AE4A` | 2008-2025 |
| 57 | Herbs | CROPS | `#7DD2FF` | 2008-2025 |
| 58 | Clover/Wildflowers | CROPS | `#E8BEFF` | 2008-2025 |
| 59 | Sod/Grass Seed | CROPS | `#AEFFDD` | 2008-2025 |
| 60 | Switchgrass | CROPS | `#00AE4A` | 2008-2025 |
| 61 | Fallow/Idle Cropland | NON-CROP | `#BEBE77` | 2008-2025 |
| 62 | Pasture/Grass | NON-CROP | `#000000` | none |
| 63 | Forest | NON-CROP | `#92CC92` | 2010 |
| 64 | Shrubland | NON-CROP | `#C5D59E` | none |
| 65 | Barren | NON-CROP | `#CCBEA2` | none |
| 66 | Cherries | CROPS | `#FF00FF` | 2008-2025 |
| 67 | Peaches | CROPS | `#FF8EAA` | 2008-2025 |
| 68 | Apples | CROPS | `#B9004F` | 2008-2025 |
| 69 | Grapes | CROPS | `#6F4488` | 2008-2025 |
| 70 | Christmas Trees | CROPS | `#007777` | 2008-2025 |
| 71 | Other Tree Crops | CROPS | `#B09A6F` | 2008-2025 |
| 72 | Citrus | CROPS | `#FFFF7D` | 2008-2025 |
| 74 | Pecans | CROPS | `#B56F5B` | 2008-2025 |
| 75 | Almonds | CROPS | `#00A482` | 2008-2025 |
| 76 | Walnuts | CROPS | `#E9D5AE` | 2008-2025 |
| 77 | Pears | CROPS | `#B09A6F` | 2008-2025 |
| 81 | Clouds/No Data | OTHER | `#F1F1F1` | none |
| 82 | Developed | OTHER | `#9A9A9A` | none |
| 83 | Water | OTHER | `#4A6FA2` | none |
| 87 | Wetlands | OTHER | `#7DB0B0` | 2010 |
| 88 | Nonag/Undefined | OTHER | `#E8FFBE` | none |
| 92 | Aquaculture | OTHER | `#00FFFF` | 2008-2025 |
| 111 | Open Water | NLCD-DERIVED CLASSES | `#4A6FA2` | 2008-2025 |
| 112 | Perennial Ice/Snow | NLCD-DERIVED CLASSES | `#D2E1F8` | 2008-2025 |
| 121 | Developed/Open Space | NLCD-DERIVED CLASSES | `#9A9A9A` | 2008-2025 |
| 122 | Developed/Low Intensity | NLCD-DERIVED CLASSES | `#9A9A9A` | 2008-2025 |
| 123 | Developed/Med Intensity | NLCD-DERIVED CLASSES | `#9A9A9A` | 2008-2025 |
| 124 | Developed/High Intensity | NLCD-DERIVED CLASSES | `#9A9A9A` | 2008-2025 |
| 131 | Barren | NLCD-DERIVED CLASSES | `#CCBEA2` | 2008-2025 |
| 141 | Deciduous Forest | NLCD-DERIVED CLASSES | `#92CC92` | 2008-2025 |
| 142 | Evergreen Forest | NLCD-DERIVED CLASSES | `#92CC92` | 2008-2025 |
| 143 | Mixed Forest | NLCD-DERIVED CLASSES | `#92CC92` | 2008-2025 |
| 152 | Shrubland | NLCD-DERIVED CLASSES | `#C5D59E` | 2008-2025 |
| 176 | Grassland/Pasture | NLCD-DERIVED CLASSES | `#E8FFBE` | 2008-2025 |
| 190 | Woody Wetlands | NLCD-DERIVED CLASSES | `#7DB0B0` | 2008-2025 |
| 195 | Herbaceous Wetlands | NLCD-DERIVED CLASSES | `#7DB0B0` | 2008-2025 |
| 204 | Pistachios | CROPS | `#00FF8B` | 2008-2025 |
| 205 | Triticale | CROPS | `#D59EBB` | 2008-2025 |
| 206 | Carrots | CROPS | `#FF6666` | 2008-2025 |
| 207 | Asparagus | CROPS | `#FF6666` | 2008-2025 |
| 208 | Garlic | CROPS | `#FF6666` | 2008-2025 |
| 209 | Cantaloupes | CROPS | `#FF6666` | 2008-2025 |
| 210 | Prunes | CROPS | `#FF8EAA` | 7 of 18 |
| 211 | Olives | CROPS | `#334833` | 2008-2025 |
| 212 | Oranges | CROPS | `#E36F25` | 2008-2025 |
| 213 | Honeydew Melons | CROPS | `#FF6666` | 2008-2025 |
| 214 | Broccoli | CROPS | `#FF6666` | 2008-2025 |
| 215 | Avocados | CROPS | `#66994B` | 2018-2025 |
| 216 | Peppers | CROPS | `#FF6666` | 2008-2025 |
| 217 | Pomegranates | CROPS | `#B09A6F` | 2008-2025 |
| 218 | Nectarines | CROPS | `#FF8EAA` | 2008-2025 |
| 219 | Greens | CROPS | `#FF6666` | 2008-2025 |
| 220 | Plums | CROPS | `#FF8EAA` | 2008-2025 |
| 221 | Strawberries | CROPS | `#FF6666` | 2008-2025 |
| 222 | Squash | CROPS | `#FF6666` | 2008-2025 |
| 223 | Apricots | CROPS | `#FF8EAA` | 2008-2025 |
| 224 | Vetch | CROPS | `#00AE4A` | 2008-2025 |
| 225 | Dbl Crop WinWht/Corn | CROPS | `#FFD200` | 2008-2025 |
| 226 | Dbl Crop Oats/Corn | CROPS | `#FFD200` | 2008-2025 |
| 227 | Lettuce | CROPS | `#FF6666` | 2008-2025 |
| 228 | Dbl Crop Triticale/Corn | CROPS | `#FFD200` | 2019-2025 |
| 229 | Pumpkins | CROPS | `#FF6666` | 2008-2025 |
| 230 | Dbl Crop Lettuce/Durum Wht | CROPS | `#886153` | 9 of 18 |
| 231 | Dbl Crop Lettuce/Cantaloupe | CROPS | `#FF6666` | 16 of 18 |
| 232 | Dbl Crop Lettuce/Cotton | CROPS | `#FF2525` | 17 of 18 |
| 233 | Dbl Crop Lettuce/Barley | CROPS | `#E1007B` | 12 of 18 |
| 234 | Dbl Crop Durum Wht/Sorghum | CROPS | `#FF9E0A` | 2008-2014 |
| 235 | Dbl Crop Barley/Sorghum | CROPS | `#FF9E0A` | 7 of 18 |
| 236 | Dbl Crop WinWht/Sorghum | CROPS | `#A46F00` | 2008-2025 |
| 237 | Dbl Crop Barley/Corn | CROPS | `#FFD200` | 2008-2025 |
| 238 | Dbl Crop WinWht/Cotton | CROPS | `#A46F00` | 2008-2025 |
| 239 | Dbl Crop Soybeans/Cotton | CROPS | `#256F00` | 11 of 18 |
| 240 | Dbl Crop Soybeans/Oats | CROPS | `#256F00` | 2008-2025 |
| 241 | Dbl Crop Corn/Soybeans | CROPS | `#FFD200` | 2008-2025 |
| 242 | Blueberries | CROPS | `#000099` | 2008-2025 |
| 243 | Cabbage | CROPS | `#FF6666` | 2008-2025 |
| 244 | Cauliflower | CROPS | `#FF6666` | 2008-2025 |
| 245 | Celery | CROPS | `#FF6666` | 2008-2025 |
| 246 | Radishes | CROPS | `#FF6666` | 2008-2025 |
| 247 | Turnips | CROPS | `#FF6666` | 2008-2025 |
| 248 | Eggplants | CROPS | `#FF6666` | 2008-2025 |
| 249 | Gourds | CROPS | `#FF6666` | 2008-2025 |
| 250 | Cranberries | CROPS | `#FF6666` | 2008-2025 |
| 254 | Dbl Crop Barley/Soybeans | CROPS | `#256F00` | 2008-2025 |

## Accuracy and limitations

- NASS: "The Producer's Accuracy is generally 85% to 95% correct for the major crop-specific land cover categories." Accuracy by state, class and year is in the metadata files on [NASS's metadata page](https://www.nass.usda.gov/Research_and_Science/Cropland/metadata/meta.php); this mirror does not copy those tables.
- NASS: "The accuracy of the CDL non-agricultural land cover classes are entirely dependent upon the NLCD. Thus, the USDA NASS recommends that users consider the NLCD for studies involving non-agricultural land cover."
- Pixel counts are not acreage estimates. NASS's FAQ: "Counting pixels and multiplying by the area of each pixel will result in biased area estimates and should be considered raw numbers needing bias correction." NASS's own CDL acreage figures "are not simple pixel counting but regression estimates using NASS survey data".
- Double crops are their own classes (for example 26, "Dbl Crop WinWht/Soybeans"). NASS's FAQ: "The CDL Program is currently not equipped to monitor triple or quad cropping practices." A winter wheat field "planted in the Fall of 2009 will be identified in the 2010 CDL, as we consider the time of harvest as the current year of production."
- From 2024 the 30 m files are resampled from NASS's 10 m map (see above), so 2023 to 2024 differences mix real change with a change of method.
- NASS recoded the 1997 to 2013 archive in January 2014: "A new category named Grass/Pasture (code 176) collapses the following historical CDL categories: Pasture/Grass (code 62), Grassland Herbaceous (code 171), and Pasture/Hay (code 181)." Code 62 still has a name in the attribute tables of 2008-2021.
- Legacy non-crop codes still hold pixels in some years: 63 Forest (2010); 87 Wetlands (2010). Include them in forest, wetland or other totals for those years.
- Hawaii, Alaska and the territories are not in the national files. NASS publishes a separate Hawaii CDL ([release page](https://www.nass.usda.gov/Research_and_Science/Cropland/Release/index.php)), not mirrored here.

## Provenance

Each year's zip comes from NASS's [release page](https://www.nass.usda.gov/Research_and_Science/Cropland/Release/index.php). tools/convert.py extracts the GeoTIFF and its attribute table, checks the CRS is NAD83 / Conus Albers and the grid 30 m, writes the COG with `gdal_translate -of COG` (DEFLATE, 512 px blocks, mode overviews, nodata 0, `-a_srs EPSG:5070`), then reads both files block by block and stops on any differing pixel. The class codes and colour table are NASS's, unchanged. tools/make_overview.py builds the overviews. The sha256 of every file, the zip included, is in the item's `file:checksum`. The [source repository](https://github.com/portolan-mirrors/usda-cdl) holds the tools and documents the yearly sync.

Other copies: [CroplandCROS](https://croplandcros.scinet.usda.gov/) (NASS's viewer and clip tool), and an [Icechunk Zarr store](https://source.coop/chill/usda-cropland-data-layer) of the same years on Source Cooperative, built and owned by someone else, which this catalog links but does not include.

## License and citation

Public domain. NASS's metadata: "The USDA NASS Cropland Data Layer is considered public domain and free to redistribute." Its use constraint adds that the data are "provided to the public as is" and that "The USDA NASS does not warrant any conclusions drawn from these data." U.S. government works are [not subject to copyright](https://www.usa.gov/government-copyright) in the United States.

NASS's metadata gives this citation for the newest year; each item's `sci:citation` follows the same form with its own year and release date:

> United States Department of Agriculture (USDA) National Agricultural Statistics Service (NASS), 20260227, 2025 Cropland Data Layer: USDA NASS, USDA NASS Marketing and Information Services Office, Washington, D.C.
