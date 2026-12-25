#!/usr/bin/env python3
"""Run every SQL and Python fence in the published docs; fail on an error or
an empty result, and check the claims the docs make about the results.

The docs under catalog/ are the only copy of the queries: this reads them
from the Markdown. SQL runs in DuckDB (with httpfs), Python in a subprocess
with this interpreter. A fence preceded by ``<!-- no-rows -->`` may print
nothing. A fence followed by a ``text`` fence is an example whose printed
output the docs quote: the run must print the same lines. An HTML comment
holding a SELECT or WITH query is a claim check for the text above it: the
query returns the rows that would disprove the claim, so it must return none.

    python tests/test_doc_queries.py                     # the published URLs
    DOCS_BASE=catalog python tests/test_doc_queries.py   # the item index of
                                                         # the local tree
"""
import os
import re
import subprocess
import sys
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parent.parent
CATALOG = ROOT / "catalog"
PUBLIC = "https://data.source.coop/portolan-mirrors/usda-cdl"
LOCAL = os.environ.get("DOCS_BASE")
FENCE = re.compile(r"(<!-- no-rows -->\s*)?```(sql|python)\n(.*?)```"
                   r"(?:\n\n[^\n`]*\n\n```text\n(.*?)```)?", re.S)


def docs() -> list[Path]:
    return sorted(p for p in CATALOG.rglob("*.md") if p.name in ("README.md", "AGENTS.md"))


def localize(code: str) -> str:
    """Point the item index at the local tree; the COGs stay published."""
    if not LOCAL:
        return code
    local = str((ROOT / LOCAL).resolve())
    return code.replace(f"{PUBLIC}/cdl-30m/items.parquet", f"{local}/cdl-30m/items.parquet")


def run_sql(code: str) -> list[str]:
    con = duckdb.connect()
    con.sql("INSTALL httpfs; LOAD httpfs;")
    out = []
    for stmt in [s.strip() for s in code.split(";") if s.strip()]:
        rel = con.sql(stmt)
        if rel is not None:
            out = [repr(r) for r in rel.fetchall()]
    return out


def run_python(code: str) -> list[str]:
    proc = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True,
                          timeout=900)
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr.strip().splitlines()[-1] if proc.stderr else "failed")
    return proc.stdout.strip().splitlines()


failures, ran = [], 0
for path in docs():
    text = path.read_text()
    for m in FENCE.finditer(text):
        allow_empty, lang, code, quoted = bool(m.group(1)), m.group(2), m.group(3), m.group(4)
        where = f"{path.relative_to(ROOT)} ({lang}, line {text[:m.start()].count(chr(10)) + 1})"
        print(f"run {where}", flush=True)
        ran += 1
        try:
            lines = (run_sql if lang == "sql" else run_python)(localize(code))
        except Exception as exc:  # noqa: BLE001 - report every failing fence
            failures.append(f"{where}: {exc}")
            continue
        for line in lines[:4]:
            print(f"    {line[:200]}")
        if not lines and not allow_empty:
            failures.append(f"{where}: returned nothing")
        if quoted is not None and [ln.strip() for ln in quoted.strip().splitlines()] != \
                [ln.strip() for ln in lines]:
            failures.append(f"{where}: printed {lines}, the docs quote {quoted.splitlines()}")

CLAIM = re.compile(r"<!--\s*((?:SELECT|WITH)\b.*?)-->", re.S | re.I)
claims = 0
for path in docs():
    text = path.read_text()
    for m in CLAIM.finditer(text):
        where = f"{path.relative_to(ROOT)} (claim, line {text[:m.start()].count(chr(10)) + 1})"
        print(f"check {where}", flush=True)
        claims += 1
        try:
            rows = run_sql(localize(m.group(1)))
        except Exception as exc:  # noqa: BLE001 - report every failing claim
            failures.append(f"{where}: {exc}")
            continue
        if rows:
            failures.append(f"{where}: the claim is disproved by {rows[:5]}")

print(f"\n{ran} fence(s) run, {claims} claim check(s)")
if ran == 0:
    failures.append("no SQL or Python fence found under catalog/")
if failures:
    print("\n".join(f"FAIL {f}" for f in failures))
    sys.exit(1)
print("every documented query ran")
