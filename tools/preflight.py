"""Refuse to publish a catalog tree that is incomplete or does not match its files.

tools/publish.py calls ``problems()`` before any upload, dry run included:

* the root is this catalog, not the template placeholder, and no
  ``TODO(setup)`` survives in the root documents;
* every year in ``state/`` has its item, and every item has a state;
* ``items.parquet`` exists and holds exactly the item ids of the tree;
* every local file an asset declares has the declared size, and files under
  64 MB also the declared sha256 (the COGs are hashed when they are built,
  and rehashing 30 GB before each publish would buy nothing).

``declared_files()`` lists every hosted file the tree declares, so that
publish.py can check that each one is either local or already in the bucket
with the declared size: a CI run holds only the new year's COG, and must not
publish metadata for a file that is nowhere.

    python tools/preflight.py      # prints the problems, exits 1 if any
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STATE = ROOT / "state"
PLACEHOLDER_IDS = {"example-catalog"}
HASH_LIMIT = 64 * 1024 * 1024


def sha256_multihash(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return "1220" + digest.hexdigest()


def stac_files(base: Path) -> list[Path]:
    out = [base / "catalog.json"]
    out += sorted(base.rglob("collection.json"))
    out += sorted(p for p in base.rglob("cdl-*.json") if p.parent.name == p.stem)
    return out


def declared_files(base: Path) -> list[tuple[Path, dict]]:
    """(local path, asset) for every asset with a relative href."""
    out = []
    for doc in stac_files(base):
        if not doc.exists():
            continue
        data = json.loads(doc.read_text())
        for asset in (data.get("assets") or {}).values():
            href = asset.get("href", "")
            if "://" in href:
                continue
            out.append(((doc.parent / href).resolve(), asset))
    return out


def problems(base: Path) -> list[str]:
    out = []
    root_path = base / "catalog.json"
    if not root_path.exists():
        return [f"{root_path} is missing"]
    root = json.loads(root_path.read_text())
    if root.get("id") in PLACEHOLDER_IDS:
        out.append(f"the root catalog is the template placeholder {root['id']!r}")
    for name in ("catalog.json", "README.md", "AGENTS.md"):
        path = base / name
        if path.exists() and "TODO(setup)" in path.read_text():
            out.append(f"{name} still holds TODO(setup)")
    states = {p.stem for p in STATE.glob("cdl-*.json")}
    items = {p.stem: p for p in base.rglob("cdl-*.json") if p.parent.name == p.stem}
    for missing in sorted(states - set(items)):
        out.append(f"{missing} has a state but no item; run tools/build_catalog.py")
    for extra in sorted(set(items) - states):
        out.append(f"{items[extra].relative_to(base)} has no state in state/")
    pq = base / "cdl-30m" / "items.parquet"
    if not pq.exists():
        out.append("cdl-30m/items.parquet is missing; run tools/build_catalog.py")
    else:
        import pyarrow.parquet as papq
        ids = set(papq.read_table(pq, columns=["id"]).column("id").to_pylist())
        if ids != set(items):
            out.append(f"items.parquet holds {sorted(ids)}, the tree {sorted(items)}")
    for path, asset in declared_files(base):
        if not path.exists():
            continue
        size = path.stat().st_size
        if "file:size" in asset and size != asset["file:size"]:
            out.append(f"{path.relative_to(base.resolve())} is {size} bytes, its asset says "
                       f"{asset['file:size']}")
        elif "file:checksum" in asset and size <= HASH_LIMIT \
                and sha256_multihash(path) != asset["file:checksum"]:
            out.append(f"{path.relative_to(base.resolve())} does not match its file:checksum")
    return out


def main() -> int:
    found = problems(ROOT / "catalog")
    for p in found:
        print(p)
    return 1 if found else 0


if __name__ == "__main__":
    raise SystemExit(main())
