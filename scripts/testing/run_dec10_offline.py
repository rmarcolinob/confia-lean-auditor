"""Offline regression entry point: temporary stores, no inherited provider secrets.

Usage: python scripts/testing/run_dec10_offline.py [pytest arguments]
Test fixtures may inject identified simulated providers. No remote connection is allowed.
"""
import os
from pathlib import Path
import socket
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
STORES = ("AUTH", "INSTITUTIONAL", "SUBMISSIONS", "SUBMISSION_AUDITS", "DYNAMIC",
          "TME_CASES", "TME_EXAMS", "ASSESSMENTS", "ASSESSMENT_PARTICIPANTS",
          "TEACHER_DECISIONS", "SELF_STUDY")


def main():
    safe = {k: v for k, v in os.environ.items()
            if k in ("PATH", "HOME", "TMPDIR", "LANG", "LC_ALL", "TZ")}
    os.environ.clear()
    os.environ.update(safe)
    folder = Path(tempfile.mkdtemp(prefix="confia-dec10-offline-"))
    for name in STORES:
        os.environ["CONFIA_" + name + "_DIR"] = str(folder / name.lower())
    os.environ.update(CONFIA_LEAN_AUDITOR_ROOT=str(ROOT), CONFIA_ENV="test",
                      CONFIA_DYNAMIC_LLM_ENABLED="0", CONFIA_SEMANTIC_LLM_ENABLED="0",
                      CONFIA_ENABLE_LLM_FORMAL_STEPS="0", CONFIA_TME_SEMANTIC_ENABLED="0")
    original_connect = socket.socket.connect

    def local_only(sock, address):
        if sock.family in (socket.AF_INET, socket.AF_INET6) and address[0] not in (
                "127.0.0.1", "::1", "localhost"):
            raise RuntimeError("OFFLINE_TEST: external network forbidden")
        return original_connect(sock, address)

    socket.socket.connect = local_only
    sys.path[:0] = [str(ROOT / "app"), str(ROOT / "tests"), str(ROOT)]
    os.chdir(ROOT)
    print("SIMULAÇÃO/OFFLINE · dados temporários:", folder, flush=True)
    import pytest
    return pytest.main(sys.argv[1:] or ["tests", "-q", "-ra"])


if __name__ == "__main__":
    raise SystemExit(main())
