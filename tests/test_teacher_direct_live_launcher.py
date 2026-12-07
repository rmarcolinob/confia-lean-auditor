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


def preparation_request(schema="PreparationProposal"):
    return FakeRequest(schema, model=L["MODEL_PREPARATION"])


def provider_response(status="incomplete", reason=None, http_status=200, **extra):
    response = FakeResponse(L["MODEL_PREPARATION"])
    body = json.loads(response.content)
    body.update(status=status, model="gpt-4.1-2025-04-14",
                usage=dict(input_tokens=3558, output_tokens=0), **extra)
    if reason is not None:
        body["incomplete_details"] = dict(reason=reason)
    response.content = json.dumps(body).encode()
    response.status_code = http_status
    response.headers = {"x-request-id": "req-synthetic", "authorization": "SECRET HEADER"}
    return response


def interrupted_gate(tmp_path, reason=None):
    gate = L["LiveBudget"](tmp_path)
    with pytest.raises(L["DemoBudgetError"]):
        gate.send(lambda *_a, **_k: provider_response(reason=reason), None, preparation_request())
    return gate


def authorize(gate, **overrides):
    state = L["read_ledger"](gate.ledger.read_bytes())
    values = dict(expected_ledger_sha256=state["ledger_sha256"],
                  expected_halt_sha256=state["halt_sha256"], acknowledge_unknown_reason=True)
    values.update(overrides)
    return gate.authorize_preparation_diagnostic(**values)


@pytest.mark.parametrize("reason", [None, "max_output_tokens", "content_filter"])
def test_incomplete_preserves_selected_metadata_without_guessing_zero_output(tmp_path, reason):
    gate = interrupted_gate(tmp_path, reason)
    rows = [json.loads(line) for line in gate.ledger.read_text().splitlines()]
    response, halt = rows[-2:]
    assert response["http_status"] == 200 and response["status"] == "incomplete"
    assert response["output_tokens"] == 0 and response["input_tokens"] == 3558
    assert response.get("incomplete_reason") == reason
    assert response["schema_name"] == "PreparationProposal"
    assert response["max_output_tokens"] == 10000 and response["model"] == "gpt-4.1"
    assert response["returned_model"] == "gpt-4.1-2025-04-14"
    assert response["response_id"] == "resp-synthetic" and response["request_id"] == "req-synthetic"
    assert halt["failure_kind"] == "provider_incomplete"
    assert L["LiveBudget"](tmp_path).halted


@pytest.mark.parametrize("schema", ["PreparationProposal", "SuggestedRubric", "SemanticReview"])
def test_records_actual_requested_schema_before_rejecting(tmp_path, schema):
    gate = L["LiveBudget"](tmp_path)
    with pytest.raises(L["DemoBudgetError"]):
        gate.send(lambda *_a, **_k: provider_response(), None, preparation_request(schema))
    assert json.loads(gate.ledger.read_text().splitlines()[-2])["schema_name"] == schema


def test_http_and_transport_have_distinct_diagnostics(tmp_path):
    gate = L["LiveBudget"](tmp_path / "http")
    with pytest.raises(L["DemoBudgetError"]):
        gate.send(lambda *_a, **_k: provider_response(status="failed", http_status=429,
            error=dict(code="rate_limit_exceeded", type="rate_limit_error", message="PRIVATE STUDENT")),
            None, preparation_request())
    rows = [json.loads(line) for line in gate.ledger.read_text().splitlines()]
    assert rows[-1]["failure_kind"] == "provider_http_error"
    assert rows[-2]["provider_error_code"] == "rate_limit_exceeded"
    assert rows[-2]["provider_error_type"] == "rate_limit_error"
    other = L["LiveBudget"](tmp_path / "transport")
    def failed(*_a, **_k):
        raise TimeoutError("PRIVATE TOKEN AND STUDENT")
    with pytest.raises(L["DemoBudgetError"]):
        other.send(failed, None, preparation_request())
    assert json.loads(other.ledger.read_text().splitlines()[-1])["failure_kind"] == "transport_error"
    assert "PRIVATE" not in gate.ledger.read_text() + other.ledger.read_text()


def test_allowlist_discards_free_text_malformed_metadata_and_partial_output(tmp_path):
    gate = L["LiveBudget"](tmp_path)
    response = provider_response(id="PRIVATE ID WITH SPACES", error=dict(code="x"*1000,
        type=["PRIVATE"], message="PRIVATE ERROR"), output=[dict(content=[dict(text="PRIVATE SOLUTION")])])
    data = json.loads(response.content)
    data.update(incomplete_details=dict(reason="PRIVATE REASON WITH SPACES"),
                model="PRIVATE MODEL", usage=dict(input_tokens=True, output_tokens="PRIVATE", total_tokens=-1))
    response.content = json.dumps(data).encode()
    response.headers["x-request-id"] = "PRIVATE REQUEST ID"
    with pytest.raises(L["DemoBudgetError"]):
        gate.send(lambda *_a, **_k: response, None, preparation_request())
    text = gate.ledger.read_text()
    assert "PRIVATE" not in text and "SECRET" not in text and "Teste" not in text
    recorded = json.loads(text.splitlines()[-2])
    assert not {"response_id", "request_id", "returned_model", "incomplete_reason", "input_tokens", "output_tokens", "total_tokens", "provider_error_code", "provider_error_type"} & recorded.keys()


def test_recovery_requires_explicit_acknowledgment_and_exact_snapshot(tmp_path):
    gate = interrupted_gate(tmp_path)
    before = gate.ledger.read_bytes()
    for options in (dict(acknowledge_unknown_reason=False), dict(expected_ledger_sha256="0"*64),
                    dict(expected_halt_sha256="0"*64)):
        with pytest.raises(L["DemoBudgetError"]): authorize(gate, **options)
        assert gate.ledger.read_bytes() == before
    calls = []
    with pytest.raises(L["DemoBudgetError"]):
        gate.send(lambda *_a, **_k: calls.append(1), None, preparation_request())
    assert not calls and gate.ledger.read_bytes() == before


def test_new_halt_and_other_writer_invalidate_stale_authorization(tmp_path):
    gate = interrupted_gate(tmp_path)
    old = L["read_ledger"](gate.ledger.read_bytes())
    writer = L["LiveBudget"](tmp_path)
    writer.record(kind="halted", call=writer.calls, error_type="DemoBudgetError", failure_kind="transport_error")
    changed = gate.ledger.read_bytes()
    with pytest.raises(L["DemoBudgetError"]):
        gate.authorize_preparation_diagnostic(expected_ledger_sha256=old["ledger_sha256"],
            expected_halt_sha256=old["halt_sha256"], acknowledge_unknown_reason=True)
    assert gate.ledger.read_bytes() == changed


def test_one_authorization_one_preparation_preserves_history_and_reservations(tmp_path):
    gate = interrupted_gate(tmp_path)
    before = gate.ledger.read_bytes()
    calls_before, reserve_before = gate.calls, gate.reserved
    cap_before = gate.cap_usd, gate.max_calls
    permit = authorize(gate)
    assert gate.ledger.read_bytes().startswith(before)
    assert (gate.calls, gate.reserved) == (calls_before, reserve_before)
    assert gate.halted
    calls = []
    def success(*_a, **_k):
        calls.append(1)
        return provider_response(status="completed")
    gate.send(success, None, preparation_request())
    assert gate.calls == calls_before + 1 and gate.reserved == reserve_before + L["Decimal"]("0.28")
    assert (gate.cap_usd, gate.max_calls) == cap_before
    assert gate.ledger.read_bytes().startswith(before)
    assert permit in gate.ledger.read_text()
    for instance in (gate, L["LiveBudget"](tmp_path)):
        with pytest.raises(L["DemoBudgetError"]): instance.send(success, None, preparation_request())
    assert len(calls) == 1 and gate.halted


def test_restart_never_activates_unused_diagnostic_authorization(tmp_path):
    gate = interrupted_gate(tmp_path)
    authorize(gate)
    before = gate.ledger.read_bytes()
    restarted = L["LiveBudget"](tmp_path)
    calls = []
    with pytest.raises(L["DemoBudgetError"]):
        restarted.send(lambda *_a, **_k: calls.append(1), None, preparation_request())
    with pytest.raises(L["DemoBudgetError"]): authorize(restarted)
    assert not calls and gate.ledger.read_bytes() == before


@pytest.mark.parametrize("schema", ["SuggestedRubric", "SemanticReview", "dynamic_credit_decision"])
def test_diagnostic_never_authorizes_followup_stages(tmp_path, schema):
    gate = interrupted_gate(tmp_path)
    authorize(gate)
    request = (FakeRequest(schema, reasoning={"effort":"medium"}) if schema == "dynamic_credit_decision"
               else preparation_request(schema))
    calls = []
    with pytest.raises(L["DemoBudgetError"]):
        gate.send(lambda *_a, **_k: calls.append(1), None, request)
    assert not calls and gate.calls == 1 and gate.halted
    assert L["LiveBudget"](tmp_path).halted


@pytest.mark.parametrize("when", ["before_authorization", "after_authorization"])
def test_stop_prevents_recovery_and_remains_blocked(tmp_path, when):
    gate = interrupted_gate(tmp_path)
    before = gate.ledger.read_bytes()
    if when == "after_authorization": authorize(gate)
    (tmp_path / "STOP").touch()
    calls = []
    if when == "before_authorization":
        with pytest.raises(L["DemoBudgetError"]): authorize(gate)
        assert gate.ledger.read_bytes() == before
    else:
        with pytest.raises(L["DemoBudgetError"]):
            gate.send(lambda *_a, **_k: calls.append(1), None, preparation_request())
        assert json.loads(gate.ledger.read_text().splitlines()[-1])["failure_kind"] == "manual_stop"
    assert not calls and gate.calls == 1


def test_remaining_reserve_cannot_be_extended_by_recovery(tmp_path):
    gate = L["LiveBudget"](tmp_path)
    for _ in range(35):
        gate.send(lambda *_a, **_k: provider_response(status="completed"), None, preparation_request())
    gate.record(kind="halted", call=gate.calls, error_type="DemoBudgetError", failure_kind="transport_error")
    before = gate.ledger.read_bytes()
    assert gate.reserved == L["Decimal"]("9.80")
    with pytest.raises(L["DemoBudgetError"], match="Orçamento insuficiente"): authorize(gate)
    assert gate.ledger.read_bytes() == before


@pytest.mark.parametrize("reason", ["content_filter", "refusal"])
def test_known_filter_or_refusal_is_not_retryable(tmp_path, reason):
    gate = interrupted_gate(tmp_path, reason)
    before = gate.ledger.read_bytes()
    with pytest.raises(L["DemoBudgetError"]): authorize(gate)
    assert gate.ledger.read_bytes() == before


def test_new_failure_consumes_permit_and_records_new_interruption(tmp_path):
    gate = interrupted_gate(tmp_path)
    old_halt = L["read_ledger"](gate.ledger.read_bytes())["halt_sha256"]
    authorize(gate)
    with pytest.raises(L["DemoBudgetError"]):
        gate.send(lambda *_a, **_k: provider_response(reason="max_output_tokens"), None, preparation_request())
    state = L["read_ledger"](gate.ledger.read_bytes())
    assert state["calls"] == 2 and state["reserved"] == L["Decimal"]("0.56")
    assert state["halt_sha256"] != old_halt
    assert state["response"]["incomplete_reason"] == "max_output_tokens"
    assert gate.halted and L["LiveBudget"](tmp_path).halted


@pytest.mark.parametrize("broken", [b"{bad\n", b"", b'{"kind":"plan","cap_usd":"10.00"}'])
def test_invalid_history_never_recovered_or_rewritten(tmp_path, broken):
    (tmp_path / "provider-ledger.jsonl").write_bytes(broken)
    with pytest.raises(L["DemoBudgetError"]): L["LiveBudget"](tmp_path)
    assert (tmp_path / "provider-ledger.jsonl").read_bytes() == broken


@pytest.mark.parametrize("raw_output", ["{not json", '{"not_a_proposal":true}'])
def test_completed_invalid_content_is_rejected_by_existing_provider_and_recorded(tmp_path, monkeypatch, raw_output):
    from types import SimpleNamespace
    import openai
    from confia_lean_auditor.dynamic.provider import OpenAIPreparationProvider, ProviderFailure
    from confia_lean_auditor.dynamic.preparation_models import PreparationProposal
    gate = interrupted_gate(tmp_path)
    authorize(gate)
    monkeypatch.setenv("CONFIA_DYNAMIC_LLM_ENABLED", "1")
    monkeypatch.setenv("OPENAI_API_KEY", "synthetic-not-a-real-key")
    class Client:
        def __init__(self, **_kw): self.responses = self
        def __enter__(self): return self
        def __exit__(self, *_a): pass
        def create(self, **_kw):
            gate.send(lambda *_a, **_k: provider_response(status="completed"), None, preparation_request())
            return SimpleNamespace(status="completed", output_text=raw_output,
                                   model="gpt-4.1-2025-04-14", id="resp-synthetic")
    monkeypatch.setattr(openai, "OpenAI", Client)
    with pytest.raises(ProviderFailure) as failure:
        gate.observe_preparation(OpenAIPreparationProvider.generate, OpenAIPreparationProvider(),
                                 "prepare", {"statement":"synthetic input"}, PreparationProposal)
    assert failure.value.code == "PROVIDER_INVALID_OUTPUT"
    state = L["read_ledger"](gate.ledger.read_bytes())
    assert state["halt"]["failure_kind"] == "content_validation_error"
    assert gate.halted and state["calls"] == 2
    assert raw_output not in gate.ledger.read_text()


def test_successful_schema_validation_keeps_diagnostic_blocked(tmp_path, monkeypatch):
    from types import SimpleNamespace
    import openai
    from confia_lean_auditor.dynamic.provider import OpenAIPreparationProvider
    from confia_lean_auditor.dynamic.preparation_models import PreparationProposal
    gate = interrupted_gate(tmp_path)
    authorize(gate)
    monkeypatch.setenv("CONFIA_DYNAMIC_LLM_ENABLED", "1")
    monkeypatch.setenv("OPENAI_API_KEY", "synthetic-not-a-real-key")
    raw = json.dumps(dict(mathematical_domain="Álgebra", normalized_problem="Enunciado sintético",
        data=[], assumptions=[], objects=[], target="Examinar dados", expects_unique_result=False,
        candidate_reference_solutions=[], alternative_strategies=[], warnings=[], uncertainties=[]))
    class Client:
        def __init__(self, **_kw): self.responses = self
        def __enter__(self): return self
        def __exit__(self, *_a): pass
        def create(self, **_kw):
            gate.send(lambda *_a, **_k: provider_response(status="completed"), None, preparation_request())
            return SimpleNamespace(status="completed", output_text=raw, model="gpt-4.1", id="resp-synthetic")
    monkeypatch.setattr(openai, "OpenAI", Client)
    result, _ = gate.observe_preparation(OpenAIPreparationProvider.generate, OpenAIPreparationProvider(),
                                        "prepare", {"statement":"synthetic input"}, PreparationProposal)
    assert isinstance(result, PreparationProposal)
    state = L["read_ledger"](gate.ledger.read_bytes())
    assert state["records"][-1]["kind"] == "diagnostic_validated"
    assert state["halted"] and gate.halted and L["LiveBudget"](tmp_path).halted
    assert not any(e["kind"] in {"budget_extension", "dynamic_budget_extension"} for e in state["records"])
    assert raw not in gate.ledger.read_text()


def test_incomplete_even_with_valid_partial_json_is_not_returned(tmp_path):
    gate = L["LiveBudget"](tmp_path)
    response = provider_response(output=[dict(content=[dict(type="output_text", text='{"criteria":[]}')])])
    with pytest.raises(L["DemoBudgetError"]):
        gate.send(lambda *_a, **_k: response, None, preparation_request("SuggestedRubric"))
    assert gate.halted and '"criteria"' not in gate.ledger.read_text()


def test_ledger_change_after_authorization_blocks_before_transport(tmp_path):
    gate = interrupted_gate(tmp_path)
    authorize(gate)
    another = L["LiveBudget"](tmp_path)
    another.record(kind="halted", call=another.calls, failure_kind="manual_stop", error_type="DemoBudgetError")
    before = gate.ledger.read_bytes()
    calls = []
    with pytest.raises(L["DemoBudgetError"]):
        gate.send(lambda *_a, **_k: calls.append(1), None, preparation_request())
    assert not calls and gate.ledger.read_bytes() == before


def test_legacy_unknown_incident_can_be_explicitly_diagnosed_without_rewriting(tmp_path):
    gate = L["LiveBudget"](tmp_path)
    gate.record(kind="reserved", call=1, group="preparation", model="gpt-4.1", reserved_usd="0.28")
    gate.record(kind="response", call=1, http_status=200, status="incomplete", output_tokens=0)
    gate.record(kind="halted", call=1, error_type="DemoBudgetError")
    before = gate.ledger.read_bytes()
    gate = L["LiveBudget"](tmp_path)
    authorize(gate)
    authorization = json.loads(gate.ledger.read_text().splitlines()[-1])
    assert authorization["unknown_reason"] is True and authorization["acknowledged_unknown_reason"] is True
    assert gate.calls == 1 and gate.reserved == L["Decimal"]("0.28")
    assert gate.ledger.read_bytes().startswith(before)
    assert "incomplete_reason" not in gate.ledger.read_text()


@pytest.mark.parametrize("args", [
    ["--authorize-preparation-diagnostic"],
    ["--serve", "--authorize-preparation-diagnostic"],
    ["--expected-ledger-sha256", "a"*64],
    ["--acknowledge-unknown-reason"],
    ["--serve", "--authorize-preparation-diagnostic", "--authorize-dynamic-run",
     "--expected-ledger-sha256", "a"*64, "--expected-halt-sha256", "b"*64],
])
def test_cli_invalid_recovery_flags_fail_before_configuration(monkeypatch, args):
    import sys
    monkeypatch.setattr(sys, "argv", ["launcher", *args])
    def forbidden(): pytest.fail("Must not configure environment or read credentials")
    monkeypatch.setitem(L["main"].__globals__, "configure", forbidden)
    with pytest.raises(SystemExit) as error: L["main"]()
    assert error.value.code == 2


def test_incomplete_response_before_halt_write_still_blocks_restart(tmp_path):
    gate = L["LiveBudget"](tmp_path)
    gate.record(kind="reserved", call=1, reserved_usd="0.28", group="preparation", model="gpt-4.1")
    gate.record(kind="response", call=1, http_status=200, status="incomplete", output_tokens=0)
    original = gate.ledger.read_bytes()
    restarted = L["LiveBudget"](tmp_path)
    assert restarted.halted
    with pytest.raises(L["DemoBudgetError"]):
        restarted.send(lambda *_a, **_k: pytest.fail("No transport"), None, preparation_request())
    assert gate.ledger.read_bytes() == original


def test_dangling_stop_is_not_ignored(tmp_path):
    gate = interrupted_gate(tmp_path)
    (tmp_path / "STOP").symlink_to(tmp_path / "missing-stop-target")
    original = gate.ledger.read_bytes()
    with pytest.raises(L["DemoBudgetError"], match="STOP"): authorize(gate)
    assert gate.ledger.read_bytes() == original


def test_http200_provider_failure_is_not_content_validation_failure(tmp_path):
    gate = L["LiveBudget"](tmp_path)
    with pytest.raises(L["DemoBudgetError"]):
        gate.send(lambda *_a, **_k: provider_response(status="failed", error=dict(code="server_error")),
                  None, preparation_request())
    row = json.loads(gate.ledger.read_text().splitlines()[-1])
    assert row["failure_kind"] == "provider_response_error"
