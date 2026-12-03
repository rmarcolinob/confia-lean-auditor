"""Local-only regressions for the real-provider 10 December launcher.

These tests never create an OpenAI client or send a real network request.
"""
import json
from pathlib import Path
import runpy

import pytest

ROOT = Path(__file__).resolve().parents[1]
L = runpy.run_path(str(ROOT / "scripts/run_teacher_direct_live.py"))


class FakeRequest:
    method = "POST"
    url = "https://api.openai.com/v1/responses"

    def __init__(self, schema, model=None, output=None, reasoning=None):
        model = model or L["MODEL_SEMANTIC"]
        output = output or (4000 if model == L["MODEL_SEMANTIC"] else 10000)
        self.body = json.dumps(dict(
            model=model, store=False, max_output_tokens=output,
            input=[dict(role="system", content="Teste"), dict(role="user", content="{}")],
            text=dict(format=dict(type="json_schema", name=schema, strict=True)),
            **(dict(reasoning=reasoning) if reasoning else {})),
            ensure_ascii=False,
        ).encode()

    def read(self):
        return self.body


class FakeResponse:
    status_code = 200

    def __init__(self, model):
        self.content = json.dumps(dict(
            id="resp-synthetic",
            model=model,
            status="completed",
            usage=dict(input_tokens=18, output_tokens=10)),
            ensure_ascii=False,
        ).encode()

    def read(self):
        return self.content


def test_specialized_and_dynamic_use_actual_semantic_transport_contract():
    for schema in ("rubric_decision", "dynamic_credit_decision"):
        req = FakeRequest(schema, reasoning={"effort": "medium"})
        budget = L["LiveBudget"].__new__(L["LiveBudget"])
        group, model, out, raw = budget.classify(req)
        assert (group, model, out) == ("semantic", "gpt-6.1-sol", 4000)
        assert raw == req.body


@pytest.mark.parametrize("schema", ["PreparationProposal", "SuggestedRubric", "SemanticReview"])
def test_teacher_preparation_rubric_schemas(schema):
    req = FakeRequest(schema, model=L["MODEL_PREPARATION"], output=10000)
    budget = L["LiveBudget"].__new__(L["LiveBudget"])
    assert budget.classify(req)[:3] == ("preparation", "gpt-4.1", 10000)


def test_no_unexpected_schema_or_external_url_allowed():
    budget = L["LiveBudget"].__new__(L["LiveBudget"])
    with pytest.raises(L["DemoBudgetError"]):
        budget.classify(FakeRequest("unknown"))
    req = FakeRequest("rubric_decision", reasoning={"effort": "medium"})
    req.url = "https://untrusted.invalid/v1/responses"
    with pytest.raises(L["DemoBudgetError"]):
        budget.classify(req)


def test_budget_reservation_persists_across_process_restarts(tmp_path):
    gate = L["LiveBudget"](tmp_path)
    calls = []
    req = FakeRequest("rubric_decision", reasoning={"effort": "medium"})

    def fake_send(client, request, **options):
        calls.append((client, request))
        return FakeResponse(L["MODEL_SEMANTIC"])

    gate.send(fake_send, object(), req)
    assert len(calls) == 1
    assert gate.calls == 1
    assert gate.reserved > 0
    recovered = L["LiveBudget"](tmp_path)
    assert recovered.calls == 1
    assert recovered.reserved == gate.reserved
    assert len([json.loads(line) for line in recovered.ledger.read_text().splitlines()
                if json.loads(line)["kind"] == "reserved"]) == 1


def test_budget_limit_prevents_external_request(tmp_path):
    gate = L["LiveBudget"](tmp_path)
    gate.calls = L["MAX_CALLS"]
    requests = []
    with pytest.raises(L["DemoBudgetError"]):
        gate.send(lambda *_args, **_kw: requests.append(1), object(),
                  FakeRequest("rubric_decision", reasoning={"effort": "medium"}))
    assert not requests
    assert gate.halted
    assert L["LiveBudget"](tmp_path).halted


def test_no_key_fails_before_credential_or_environment_changes(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    with pytest.raises(SystemExit, match="OPENAI_API_KEY"):
        L["configure"]()


def test_explicit_budget_extension_preserves_previous_calls_and_is_idempotent(tmp_path):
    gate = L["LiveBudget"](tmp_path)
    gate.send(
        lambda _client, _request, **_options: FakeResponse(L["MODEL_SEMANTIC"]),
        object(), FakeRequest("rubric_decision", reasoning={"effort": "medium"}))
    assert gate.calls == 1
    old_reserved = gate.reserved

    extended = L["LiveBudget"](tmp_path, authorize_extension=True)
    assert extended.calls == 1
    assert extended.reserved == old_reserved
    assert extended.cap_usd == L["EXTENDED_CAP_USD"]
    assert extended.max_calls == L["EXTENDED_MAX_CALLS"]

    restarted = L["LiveBudget"](tmp_path)
    assert restarted.cap_usd == L["EXTENDED_CAP_USD"]
    assert restarted.max_calls == L["EXTENDED_MAX_CALLS"]
    assert restarted.calls == 1
    assert restarted.reserved == old_reserved
    rows = [json.loads(line) for line in restarted.ledger.read_text().splitlines()]
    assert len([r for r in rows if r.get("kind") == "budget_extension"]) == 1

    L["LiveBudget"](tmp_path, authorize_extension=True)
    rows = [json.loads(line) for line in restarted.ledger.read_text().splitlines()]
    assert len([r for r in rows if r.get("kind") == "budget_extension"]) == 1


def test_stopped_provider_requires_diagnosis_before_budget_extension(tmp_path):
    gate = L["LiveBudget"](tmp_path)
    gate.halted = True
    gate.record(kind="halted", error_type="ProviderError")
    with pytest.raises(L["DemoBudgetError"]):
        L["LiveBudget"](tmp_path, authorize_extension=True)
    assert not any(json.loads(line).get("kind") == "budget_extension"
                   for line in gate.ledger.read_text().splitlines())


def test_dynamic_extension_adds_new_cumulative_cap_without_reset(tmp_path):
    """A third phase requires a separate explicit operator approval."""
    previous = L["LiveBudget"](tmp_path, authorize_extension=True)
    request = FakeRequest("rubric_decision", reasoning={"effort": "medium"})
    previous.send(lambda _c, _r, **_kw: FakeResponse(L["MODEL_SEMANTIC"]),
                  object(), request)
    before_calls, before_reserved = previous.calls, previous.reserved
    before = previous.ledger.read_text()

    dynamic = L["LiveBudget"](tmp_path, authorize_dynamic_run=True)
    assert dynamic.calls == before_calls
    assert dynamic.reserved == before_reserved
    assert dynamic.cap_usd == L["DYNAMIC_CAP_USD"] == 35
    assert dynamic.max_calls == L["DYNAMIC_MAX_CALLS"] == 140
    assert dynamic.ledger.read_text().startswith(before)
    events = [json.loads(line) for line in dynamic.ledger.read_text().splitlines()]
    assert len([entry for entry in events
                if entry["kind"] == "dynamic_budget_extension"]) == 1
    assert len([entry for entry in events
                if entry["kind"] == "budget_extension"]) == 1
    assert events[-1]["previous_cap_usd"] == str(L["EXTENDED_CAP_USD"])

    # Both old and new approvals are idempotent; neither may downgrade.
    for kwargs in ({}, dict(authorize_extension=True), dict(authorize_dynamic_run=True)):
        restarted = L["LiveBudget"](tmp_path, **kwargs)
        assert restarted.cap_usd == 35
        assert restarted.max_calls == 140
        assert restarted.calls == before_calls
        assert restarted.reserved == before_reserved
    assert len([json.loads(line) for line in dynamic.ledger.read_text().splitlines()
                if json.loads(line)["kind"] == "dynamic_budget_extension"]) == 1


def test_dynamic_extension_refused_without_prior_phase_and_without_new_ledger(tmp_path):
    folder = tmp_path / "missing"
    with pytest.raises(L["DemoBudgetError"], match="exige a extensão anterior"):
        L["LiveBudget"](folder, authorize_dynamic_run=True)
    path = folder / "provider-ledger.jsonl"
    assert path.exists()
    assert not any(json.loads(line)["kind"] == "dynamic_budget_extension"
                   for line in path.read_text().splitlines())
    first = L["LiveBudget"](folder)
    assert first.cap_usd == 10
    assert first.calls == 0


def test_dynamic_extension_never_revives_halted_or_stopped_ledger(tmp_path):
    first = L["LiveBudget"](tmp_path, authorize_extension=True)
    first.record(kind="halted", error_type="ProviderFailure")
    with pytest.raises(L["DemoBudgetError"], match="interrompido"):
        L["LiveBudget"](tmp_path, authorize_dynamic_run=True)
    events = [json.loads(line) for line in first.ledger.read_text().splitlines()]
    assert not any(e["kind"] == "dynamic_budget_extension" for e in events)


def test_dynamic_extension_rejects_out_of_order_or_tampered_ledger(tmp_path):
    folder = tmp_path / "invalid"
    folder.mkdir()
    ledger = folder / "provider-ledger.jsonl"
    ledger.write_text(
        json.dumps(dict(kind="plan", cap_usd="10.00", max_calls=40))+"\n"+
        json.dumps(dict(kind="dynamic_budget_extension", cap_usd="35.00",
                        max_calls=140, previous_cap_usd="25.00"))+"\n")
    with pytest.raises(L["DemoBudgetError"]):
        L["LiveBudget"](folder)
    # A malformed ledger can never be "repaired" by an authorization flag.
    with pytest.raises(L["DemoBudgetError"]):
        L["LiveBudget"](folder, authorize_dynamic_run=True)


def test_dynamic_budget_rejects_concurrent_stage_authorizations(tmp_path):
    with pytest.raises(L["DemoBudgetError"], match="uma única fase"):
        L["LiveBudget"](tmp_path, authorize_extension=True,
                        authorize_dynamic_run=True)
