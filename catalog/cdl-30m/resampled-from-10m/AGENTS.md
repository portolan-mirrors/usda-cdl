# 2024 onward: resampled from the 10 m CDL: agent guide

Items `cdl-2024` to `cdl-2025`. Read them through the collection's `items.parquet` (see [../AGENTS.md](../AGENTS.md)); this subcatalog only groups them.

- These are NASS's nearest-neighbour resamplings of its 10 m map, not a 30 m classification. A change between 2023 and 2024 can be a change of method: compare with care, and prefer aggregates over field-edge pixels.
- The attribute table comes in a different column order (Class_Names, Opacity, Histogram); tools/convert.py looks the column up by name.
