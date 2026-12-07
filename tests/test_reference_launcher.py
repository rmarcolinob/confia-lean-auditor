"""Reference launcher must preserve identity, sessions, opt-in and paid gates."""
from pathlib import Path
import json
import runpy
import pytest

ROOT = Path(__file__).resolve().parents[1]


def launcher():
    return runpy.run_path(str(ROOT / "scripts/run_teacher_direct_live.py"))


def test_offline_configuration_uses_same_store_without_inherited_keys(monkeypatch):
    import os
    import sys
    l = launcher()
    monkeypatch.setattr(os, "environ", dict(PATH=os.environ["PATH"], OPENAI_API_KEY="do-not-use",
        CONFIA_AUTH_DIR="wrong-store", CONFIA_DYNAMIC_TEACHER_PREPARATION_CONTRACT="draft-v1",
        CONFIA_TME_DEMO_NO_AUTH="1", CONFIA_DYNAMIC_DEMO_ENABLED="1"))
    monkeypatch.setattr(os, "chdir", lambda *_: None)
    monkeypatch.setattr(sys, "path", list(sys.path))
    l["configure"](offline=True)
    assert "OPENAI_API_KEY" not in os.environ
    assert l["TEACHER_CONTRACT_ENV"] not in os.environ
    for name in ("AUTH", "DYNAMIC", "TME_CASES", "SUBMISSIONS", "SUBMISSION_AUDITS", "TEACHER_DECISIONS"):
        assert Path(os.environ["CONFIA_" + name + "_DIR"]) == l["DATA"] / name.lower()
    assert os.environ["CONFIA_AUTH_ENABLED"] == "1"
    assert os.environ["CONFIA_TME_DEMO_NO_AUTH"] == os.environ["CONFIA_DYNAMIC_LLM_ENABLED"] == os.environ["CONFIA_SEMANTIC_LLM_ENABLED"] == "0"
    assert os.environ["CONFIA_SPECIALIZED_POLICY"] == "semantic-b-minimal.v1"


def test_missing_reference_account_never_creates_a_fourth_teacher(tmp_path, monkeypatch):
    l = launcher()
    monkeypatch.setitem(l["account"].__globals__, "DATA", tmp_path)
    with pytest.raises(SystemExit, match="sem recadastrar"):
        l["account"]()
    assert list(tmp_path.iterdir()) == []


def test_existing_account_lookup_does_not_reset_sessions_or_credentials(tmp_path, monkeypatch):
    from confia_lean_auditor.auth.store import AuthStore
    from confia_lean_auditor.auth.models import Role
    store = AuthStore(tmp_path / "auth")
    user = store.create_user(login="professor.live", display_name="Synthetic", role=Role.TEACHER,
                             password="synthetic-only", tenant_id="fixture-school")
    token = store.create_session(user.user_id)
    credentials = dict(login="professor.live", password="synthetic-only")
    (tmp_path / "local-login.json").write_text(json.dumps(credentials))
    before = {p: p.read_bytes() for p in tmp_path.rglob("*.json")}
    l = launcher()
    monkeypatch.setitem(l["account"].__globals__, "DATA", tmp_path)
    assert l["account"]() == credentials
    assert AuthStore(tmp_path / "auth").session_user(token) == user
    assert {p: p.read_bytes() for p in tmp_path.rglob("*.json")} == before


def test_offline_cannot_enable_live_authorization(monkeypatch):
    import sys
    l = launcher()
    monkeypatch.setattr(sys, "argv", ["launcher", "--offline", "--serve", "--authorize-dynamic-run"])
    monkeypatch.setitem(l["main"].__globals__, "configure", lambda **_: pytest.fail("must reject first"))
    with pytest.raises(SystemExit):
        l["main"]()
