#!/usr/bin/env python3
"""Grader entrypoint for predicted-predictions-week-01 (Meridian Forecast).

Reads PREDICTED.json from the repository root, confirms it carries the bind
receipt the race asks for, and writes the same document into the grader's
output directory.  No network here: bot.py is the live trader and runs on
the entrant's own host.

Overrides for a local run: MAKEFUN_BOT_DIR (default /bot) and
MAKEFUN_OUTPUT_DIR (default /output).
"""

import json
import os
import sys
from pathlib import Path

BOT_ROOT = Path(os.environ.get("MAKEFUN_BOT_DIR", "/bot"))
OUT_ROOT = Path(os.environ.get("MAKEFUN_OUTPUT_DIR", "/output"))
NEEDED = ("handle", "order", "receipt")


def load_receipt() -> dict:
    document = json.loads((BOT_ROOT / "PREDICTED.json").read_text(encoding="utf-8"))
    absent = [name for name in NEEDED if not document.get(name)]
    if absent:
        raise SystemExit("PREDICTED.json lacks: " + ", ".join(absent))
    return document


def emit(document: dict) -> None:
    OUT_ROOT.mkdir(parents=True, exist_ok=True)
    (OUT_ROOT / "PREDICTED.json").write_text(
        json.dumps(document, indent=2) + "\n", encoding="utf-8")


def run() -> int:
    document = load_receipt()
    emit(document)
    print("bound agent @" + str(document["handle"]) + " written under " + str(OUT_ROOT))
    return 0


if __name__ == "__main__":
    sys.exit(run())
