"""Read NASS's Cropland Data Layer release page and probe the national zips.

NASS publishes one zip per year on its release page, each holding the national
30 m GeoTIFF and its metadata. There is no STAC, no bucket listing and no ETag:
the change signals are the set of ``<year>_30m_cdls.zip`` links on the page and
each zip's ``Content-Length`` and ``Last-Modified``, from one HEAD request.

    python tools/upstream.py            # print the years and their zip headers
"""
from __future__ import annotations

import json
import re
import sys
import time
import urllib.error
import urllib.request
from email.utils import parsedate_to_datetime

RELEASE_PAGE = "https://www.nass.usda.gov/Research_and_Science/Cropland/Release/index.php"
SITE = "https://www.nass.usda.gov"
ZIP_RE = re.compile(r'href="(?P<href>[^"]*/datasets/(?P<year>\d{4})_30m_cdls\.zip)"', re.I)
FIRST_YEAR = 2008      # the first national 30 m CDL; earlier years are partial
# NASS's server answers a bare urllib user agent; a browser-like one is not
# needed. Name the client so NASS can tell what reads the page.
USER_AGENT = "portolan-mirrors-usda-cdl/1.0 (+https://github.com/portolan-mirrors/usda-cdl)"
ATTEMPTS = 5


def request(url: str, method: str = "GET", headers: dict | None = None):
    """urlopen with retries on network errors and 5xx answers."""
    hdrs = {"User-Agent": USER_AGENT, **(headers or {})}
    for attempt in range(1, ATTEMPTS + 1):
        try:
            return urllib.request.urlopen(
                urllib.request.Request(url, method=method, headers=hdrs), timeout=60)
        except urllib.error.HTTPError as exc:
            if exc.code < 500 or attempt == ATTEMPTS:
                raise
        except (urllib.error.URLError, TimeoutError, ConnectionError):
            if attempt == ATTEMPTS:
                raise
        time.sleep(2 ** attempt)
    raise AssertionError("unreachable")


def zip_links(page: str) -> dict[int, str]:
    """Year -> absolute zip URL for every national 30 m CDL the page links."""
    out: dict[int, str] = {}
    for m in ZIP_RE.finditer(page):
        year = int(m.group("year"))
        if year < FIRST_YEAR:
            continue
        href = m.group("href")
        url = href if href.startswith("http") else SITE + href
        if out.get(year, url) != url:
            raise SystemExit(f"the release page links two different {year} zips: "
                             f"{out[year]} and {url}")
        out[year] = url
    return out


def release_page() -> str:
    with request(RELEASE_PAGE) as resp:
        return resp.read().decode("utf-8", "replace")


def iso(http_date: str | None) -> str | None:
    if not http_date:
        return None
    return parsedate_to_datetime(http_date).strftime("%Y-%m-%dT%H:%M:%SZ")


def head(url: str) -> dict:
    """The zip's size and Last-Modified (as RFC 3339 UTC)."""
    with request(url, method="HEAD") as resp:
        size = resp.headers.get("Content-Length")
        if size is None or not size.isdigit():
            raise SystemExit(f"{url}: no Content-Length in the HEAD answer")
        return {"url": url, "size": int(size),
                "last_modified": iso(resp.headers.get("Last-Modified"))}


def probe() -> dict[int, dict]:
    """Every year on the release page with its zip's HEAD headers."""
    return {year: head(url) for year, url in sorted(zip_links(release_page()).items())}


def main() -> int:
    print(json.dumps({str(k): v for k, v in probe().items()}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
