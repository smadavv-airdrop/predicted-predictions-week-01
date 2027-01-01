"""Sandbox entrypoint for the Meridian Forecast entry (program/v1, Python 3.13).

The make.fun grader runs this file with no network access.  It only hands the
submitted bind-by-receipt file to the output directory; the live trading bot
(bot.py) runs on the entrant's own server against predicted.gg and is not
executed inside the sandbox.

Environment overrides (used by the local dry run):
  MAKEFUN_BOT_DIR     repository root (default /bot)
  MAKEFUN_OUTPUT_DIR  output directory (default /output)
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

REQUIRED_KEYS = ("handle", "order", "receipt")


def main() -> int:
    bot_dir = Path(os.environ.get("MAKEFUN_BOT_DIR", "/bot"))
    output_dir = Path(os.environ.get("MAKEFUN_OUTPUT_DIR", "/output"))
    source = bot_dir / "PREDICTED.json"
    if not source.is_file():
        print(f"missing {source}", file=sys.stderr)
        return 1
    try:
        payload = json.loads(source.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"unreadable {source}: {exc}", file=sys.stderr)
        return 1
    missing = [key for key in REQUIRED_KEYS if not payload.get(key)]
    if missing:
        print(f"PREDICTED.json is missing {', '.join(missing)}", file=sys.stderr)
        return 1

    output_dir.mkdir(parents=True, exist_ok=True)
    target = output_dir / "PREDICTED.json"
    target.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    receipt = payload["receipt"]
    print(f"wrote {target} for @{payload['handle']} "
          f"(order {receipt.get('order_id')}, seq {receipt.get('seq')})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
