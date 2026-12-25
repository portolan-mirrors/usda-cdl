#!/usr/bin/env python3
"""Unit tests of the sync's change detection (no network).

* The release page parser finds each national 30 m zip from 2008 on, and
  ignores the 10 m, confidence, cultivated and pre-2008 links.
* plan(): a year without a state is new, a changed zip size is a
  replacement, a Last-Modified change alone is a notice, a year missing from
  the page is a notice, and a forced year must be on the page.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import sync  # noqa: E402
import upstream  # noqa: E402

PAGE = """
<a href="/sites/default/files/Research_and_Science/Cropland/Release/datasets/2008_30m_cdls.zip">2008</a>
<a href="/sites/default/files/Research_and_Science/Cropland/Release/datasets/2025_30m_cdls.zip">2025</a>
<a href="/sites/default/files/Research_and_Science/Cropland/Release/datasets/2025_10m_cdls.zip">10m</a>
<a href="/sites/default/files/Research_and_Science/Cropland/Release/datasets/2023_30m_Confidence_Layer.zip">c</a>
<a href="ftp://ftp.nass.usda.gov/download/res/2004_30m_cdls.zip">2004</a>
<a href="/sites/default/files/Research_and_Science/Cropland/Release/datasets/2025_cultivated_layer.zip">cult</a>
"""

failures = []


def check(name, got, want):
    if got != want:
        failures.append(f"{name}: got {got!r}, want {want!r}")
    else:
        print(f"ok  {name}")


links = upstream.zip_links(PAGE)
check("zip links", sorted(links), [2008, 2025])
check("absolute url", links[2025],
      "https://www.nass.usda.gov/sites/default/files/Research_and_Science/Cropland/"
      "Release/datasets/2025_30m_cdls.zip")


def probe(size, lm="2026-10-05T00:00:00Z"):
    return {"url": "u", "size": size, "last_modified": lm}


def state(size, lm="2026-10-05T00:00:00Z"):
    return {"source": {"size": size, "last_modified": lm}}


p = sync.plan({2024: probe(10), 2025: probe(20)}, {2024: state(10)}, [])
check("new year", (p["new"], p["replaced"], p["due"]), ([2025], [], [2025]))
p = sync.plan({2024: probe(11)}, {2024: state(10)}, [])
check("replaced", (p["replaced"], p["due"]), ([2024], [2024]))
p = sync.plan({2024: probe(10, "2027-01-01T00:00:00Z")}, {2024: state(10)}, [])
check("date only", (p["due"], len(p["notices"])), ([], 1))
p = sync.plan({2024: probe(10)}, {2023: state(9), 2024: state(10)}, [])
check("dropped from page", (p["due"], len(p["notices"])), ([], 1))
p = sync.plan({2024: probe(10)}, {2024: state(10)}, [2024])
check("forced", p["due"], [2024])
try:
    sync.plan({2024: probe(10)}, {2024: state(10)}, [2030])
    failures.append("forcing a year NASS does not link should fail")
except SystemExit:
    print("ok  forced year must exist")

if failures:
    print("\n".join(f"FAIL {f}" for f in failures))
    sys.exit(1)
print("sync detection ok")
