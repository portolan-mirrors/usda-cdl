"""Compare the publication with this checkout.

Default: every tracked, publishable file under catalog/ (``git ls-files``,
less the dotfiles tools/publish.py never uploads) must equal its published
copy. Used by the sync's verify job and the weekly docs check.

``--ahead``: fail only when the bucket describes a year this checkout has no
state for. That happens when a sync published and its commit job failed;
publishing main then would hide the year again. publish.yml runs it before
any upload.

    python tools/compare_published.py
    python tools/compare_published.py --ahead
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
from build_catalog import COLL, PUBLIC  # noqa: E402


def fetch(url: str) -> bytes:
    return urllib.request.urlopen(url, timeout=60).read()


def tracked() -> list[str]:
    out = subprocess.run(["git", "ls-files", "catalog/"], cwd=ROOT, check=True,
                         capture_output=True, text=True).stdout.split()
    return [p for p in out if not any(part.startswith(".") for part in Path(p).parts)]


def ahead() -> int:
    try:
        coll = json.loads(fetch(f"{PUBLIC}/{COLL}/collection.json"))
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            print("nothing published yet")
            return 0
        raise
    published = set(coll.get("summaries", {}).get("cdl:year", []))
    local = {int(p.stem.split("-")[1]) for p in (ROOT / "state").glob("cdl-*.json")}
    extra = sorted(published - local)
    if extra:
        print(f"the bucket describes years this checkout lacks: {extra}. A sync published "
              "and did not commit: rerun its commit job before publishing main.")
        return 1
    print(f"published years {sorted(published)} are all in this checkout")
    return 0


def same() -> int:
    files = tracked()
    if not files:
        sys.exit("git lists no file under catalog/")
    stale = []
    for path in files:
        rel = path.removeprefix("catalog/")
        try:
            published = fetch(f"{PUBLIC}/{rel}")
        except urllib.error.HTTPError as exc:
            stale.append(f"{rel}: HTTP {exc.code}")
            continue
        if published != (ROOT / path).read_bytes():
            stale.append(f"{rel}: the published copy differs from main")
    for line in stale:
        print(f"FAIL {line}")
    print(f"{len(files) - len(stale)}/{len(files)} published copies equal main")
    return 1 if stale else 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--ahead", action="store_true",
                    help="only check that the bucket holds no year missing here")
    args = ap.parse_args()
    return ahead() if args.ahead else same()


if __name__ == "__main__":
    raise SystemExit(main())
