#!/usr/bin/env python3
"""Print read-only evidence for a later human-authorized LIVE 126 recovery.

No credentials, server, ledger writes or provider calls. Redirect stdout to a
review file; only the launcher's explicit --authorize-incident-126 consumes it.
"""
import json
from pathlib import Path
import runpy
import sys

ROOT = Path(__file__).resolve().parents[1]


def main():
    sys.path.insert(0, str(ROOT / "app"))
    live = runpy.run_path(str(ROOT / "scripts" / "run_teacher_direct_live.py"))
    plan = live["incident_126_plan"](live["DATA"])
    print(json.dumps(plan, ensure_ascii=False, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
