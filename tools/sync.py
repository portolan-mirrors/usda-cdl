"""Add the years NASS has released since the last sync, and only those.

The change signal is cheap: one GET of NASS's release page (which years it
links) and one HEAD per year's zip (Content-Length, Last-Modified), compared
with ``state/cdl-<year>.json``. NASS serves no ETag or checksum.

* A year the page links and no state holds is **new**: it is converted.
* A year whose zip size changed is **replaced** (NASS reissued it): it is
  converted again.
* A year whose zip has only a new Last-Modified is reported, not rebuilt:
  NASS's site migration in October 2026 rewrote every date with no change of
  bytes.
* A year in the state that the page no longer links stays in the catalog,
  with a notice.

Before converting anything the job checks the free disk for every due year
at once. Converting one year needs the zip and the extracted GeoTIFF, then
the GeoTIFF and the COG (measured peak below 7 GB; ``NEED_GB`` leaves
margin), and each converted year keeps its COG and overviews (``KEEP_GB``)
until the publish. If the due years do not fit it converts nothing and exits
3, and the workflow opens an issue asking for a manual rebuild. Then it converts, builds the
overviews, renders the thumbnail when the newest year changed, and rebuilds
the tree. The workflow gates, publishes and commits.

    python tools/sync.py --dry-run          # what is due, and why
    python tools/sync.py --work /tmp/cdl    # convert what is due, rebuild
    python tools/sync.py --year 2025        # rebuild one year regardless
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import upstream  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
STATE = ROOT / "state"
SUMMARY = ROOT / "work" / "sync" / "summary.json"
NEED_GB = 10   # scratch for converting one year
KEEP_GB = 2.5  # one converted year's COG, sidecar and overviews (largest so far 2.0 GB)
EXIT_MANUAL = 3


def load_states() -> dict[int, dict]:
    return {int(p.stem.split("-")[1]): json.loads(p.read_text())
            for p in sorted(STATE.glob("cdl-*.json"))}


def plan(probe: dict[int, dict], states: dict[int, dict], forced: list[int]) -> dict:
    new = sorted(y for y in probe if y not in states)
    replaced = sorted(y for y in probe if y in states
                      and probe[y]["size"] != states[y]["source"]["size"])
    notices = []
    for y in sorted(probe):
        if y in states and y not in replaced and \
                probe[y]["last_modified"] != states[y]["source"]["last_modified"]:
            notices.append(f"{y}: NASS's zip has a new Last-Modified "
                           f"({states[y]['source']['last_modified']} -> "
                           f"{probe[y]['last_modified']}) and the same size; not rebuilt")
    for y in sorted(set(states) - set(probe)):
        notices.append(f"{y}: NASS's release page no longer links this year's zip; "
                       "the catalog keeps it")
    for y in forced:
        if y not in probe:
            raise SystemExit(f"--year {y}: NASS's release page links no {y} zip")
    due = sorted(set(new) | set(replaced) | set(forced))
    return {"new": new, "replaced": replaced, "forced": sorted(forced), "due": due,
            "notices": notices}


def set_output(**values) -> None:
    path = os.environ.get("GITHUB_OUTPUT")
    if not path:
        return
    with open(path, "a") as out:
        for k, v in values.items():
            out.write(f"{k}={v}\n")


def write_summary(summary: dict) -> None:
    SUMMARY.parent.mkdir(parents=True, exist_ok=True)
    SUMMARY.write_text(json.dumps(summary, indent=1) + "\n")


def disk_shortfall(work: Path, cogs: Path, years: int) -> str | None:
    """Why the due years will not fit on disk, or None when they do."""
    cogs.mkdir(parents=True, exist_ok=True)
    work_free = shutil.disk_usage(work).free / 1e9
    cogs_free = shutil.disk_usage(cogs).free / 1e9
    if os.stat(work).st_dev == os.stat(cogs).st_dev:
        need = NEED_GB + KEEP_GB * years
        if work_free < need:
            return f"{work_free:.1f} GB free; {years} year(s) need {need:.1f} GB"
        return None
    if work_free < NEED_GB:
        return f"{work_free:.1f} GB free in {work}; converting needs {NEED_GB} GB"
    if cogs_free < KEEP_GB * years:
        return f"{cogs_free:.1f} GB free in {cogs}; {years} year(s) need {KEEP_GB * years:.1f} GB"
    return None


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--dry-run", action="store_true", help="print what is due and stop")
    ap.add_argument("--year", type=int, action="append", default=[],
                    help="rebuild this year even if unchanged (repeatable)")
    ap.add_argument("--work", type=Path, default=ROOT / "work" / "scratch",
                    help="scratch directory for the zip and the extracted GeoTIFF")
    ap.add_argument("--cogs", type=Path, default=ROOT / "work" / "cogs")
    ap.add_argument("--threads", type=int, default=os.cpu_count() or 2)
    args = ap.parse_args()

    probe = upstream.probe()
    states = load_states()
    summary = plan(probe, states, args.year)
    summary["latest"] = max(probe)
    for line in summary["notices"]:
        print(f"notice: {line}")
    print(f"due: {summary['due'] or 'nothing'} (new {summary['new']}, "
          f"replaced {summary['replaced']}, forced {summary['forced']})")
    write_summary(summary)
    set_output(changed=str(bool(summary["due"])).lower(),
               due=" ".join(map(str, summary["due"])))
    if args.dry_run or not summary["due"]:
        return 0

    args.work.mkdir(parents=True, exist_ok=True)
    summary["disk_free_gb"] = round(shutil.disk_usage(args.work).free / 1e9, 1)
    short = disk_shortfall(args.work, args.cogs, len(summary["due"]))
    if short:
        summary["manual_rebuild"] = summary["due"]
        write_summary(summary)
        set_output(manual="true")
        print(f"too little disk: {short}. Rebuild by hand (README: How this mirror "
              "stays current).")
        return EXIT_MANUAL

    import build_catalog
    import convert
    import make_overview
    import make_thumbnail
    for year in summary["due"]:
        convert.convert(year, args.work, args.cogs, args.threads, keep=False)
        make_overview.build(year, args.cogs)
    newest = max(load_states())
    if newest in summary["due"]:
        make_thumbnail.render(args.cogs / str(newest) / "overview.tif")
    build_catalog.build(args.cogs)
    summary["rebuilt"] = summary["due"]
    write_summary(summary)
    return 0


if __name__ == "__main__":
    sys.exit(main())
