"""Read-only reference identity/storage/budget report. Never prints credentials."""
import hashlib
import json
from pathlib import Path
import runpy
import subprocess

ROOT = Path(__file__).resolve().parents[1]


def source_inventory():
    files = [p for folder in ("app", "scripts", "tests", "examples/pautas", "problems", "ConfiaLeanAuditor")
             for p in (ROOT / folder).rglob("*")
             if p.is_file() and "__pycache__" not in p.parts and p.suffix != ".pyc"]
    files += [ROOT / name for name in ("pyproject.toml", "lakefile.toml", "lake-manifest.json",
                                      "lean-toolchain", "ConfiaLeanAuditor.lean")]
    return {str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(files)}


def report():
    launcher = runpy.run_path(str(ROOT / "scripts/run_teacher_direct_live.py"))
    data = launcher["DATA"]
    state = launcher["read_ledger"]((data / "budget-control/provider-ledger.jsonl").read_bytes())
    users = json.loads((data / "auth/users.json").read_text())
    teacher = users.get("professor.live", {})
    inventory = source_inventory()
    return dict(
        root=str(ROOT), branch=subprocess.check_output(["git", "branch", "--show-current"], cwd=ROOT, text=True).strip(),
        head=subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
        source_sha256=hashlib.sha256(json.dumps(inventory, sort_keys=True).encode()).hexdigest(),
        data=str(data), login=teacher.get("login"), user_id=teacher.get("user_id"),
        tenant_id=teacher.get("tenant_id"), teacher_accounts=sum(u.get("role") == "TEACHER" for u in users.values()),
        budget=dict(calls=state["calls"], max_calls=state["max_calls"],
                    reserved_usd=str(state["reserved"]), cap_usd=str(state["cap_usd"]),
                    remaining_reservation_usd=str(state["cap_usd"] - state["reserved"]),
                    halted=state["halted"], halt_kind=(state["halt"] or {}).get("failure_kind"),
                    manual_stop=launcher["manual_stop"](data / "budget-control"),
                    ledger_sha256=state["ledger_sha256"], halt_sha256=state["halt_sha256"],
                    real_provider_validated=False),
    )


if __name__ == "__main__":
    print(json.dumps(report(), ensure_ascii=False, indent=2))
