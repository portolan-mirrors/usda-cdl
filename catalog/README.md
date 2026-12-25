# USDA NASS Cropland Data Layer

[Open in data browser](https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/usda-cdl/catalog.json) · [Source repository](https://github.com/portolan-mirrors/usda-cdl) · [Report a problem](https://github.com/portolan-mirrors/usda-cdl/issues) · [Hosting repository](https://source.coop/portolan-mirrors/usda-cdl)

The [Cropland Data Layer](https://www.nass.usda.gov/Research_and_Science/Cropland/sarsfaqs2.php) is the USDA National Agricultural Statistics Service's yearly map of crops and land cover across the conterminous United States, made from satellite imagery and trained on farmers' reports to the Farm Service Agency. NASS's FAQ: "The program began in 1997 with limited coverage and in 2008 forward expanded coverage to the entire Continental United States." This catalog mirrors every national 30 m year as cloud-optimized GeoTIFFs that any GDAL, rasterio or browser client can read by range, which NASS's zipped downloads cannot be.

| Collection | Contents | Docs |
|---|---|---|
| [Cropland Data Layer, 30 m, annual](https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/usda-cdl/cdl-30m/collection.json) | 18 yearly items, 2008 to 2025 | [README](cdl-30m/README.md) · [AGENTS](cdl-30m/AGENTS.md) |

Public domain, from NASS. The collection README has the class dictionary, NASS's accuracy statements and caveats, and the citation. The agent guide is [AGENTS.md](AGENTS.md).

The mirror is maintained in [portolan-mirrors/usda-cdl](https://github.com/portolan-mirrors/usda-cdl), which checks NASS's release page every week and adds each new year. Contact: nissim@radiant.earth.
