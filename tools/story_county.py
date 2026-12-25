"""Run the README's Story County recipe and record what it printed.

The collection README quotes the output of its own corn-acres example. This
runs that exact code (build_catalog.STORY_PY, against the published COG and
item index) and writes the output to tools/story_county.json, which
build_catalog.py quotes. tests/test_doc_queries.py runs the recipe again and
fails if the output no longer matches the quote.

    python tools/story_county.py
"""
from __future__ import annotations

import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
from build_catalog import story_block  # noqa: E402

OUT = ROOT / "tools" / "story_county.json"


def main() -> int:
    proc = subprocess.run([sys.executable, "-c", story_block()], capture_output=True,
                          text=True, timeout=900)
    if proc.returncode != 0:
        sys.exit(proc.stderr)
    OUT.write_text(json.dumps({"date": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
                               "output": proc.stdout}, indent=1) + "\n")
    print(proc.stdout, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
