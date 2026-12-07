"""Offline incident replay + real SDK/provider/service over httpx.MockTransport."""
import json
import socket
from types import SimpleNamespace
from uuid import uuid4

import httpx
import openai
import pytest

from test_teacher_operational_live import mod as live, synthetic_gate, authorize
from test_dynamic_dy1 import ACTOR, create
from test_dynamic_dy2 import ControlledProvider, prepare, proposal, suggestion, suggest
from confia_lean_auditor.dynamic import store as store_module
from confia_lean_auditor.dynamic.store import DynamicStore
from confia_lean_auditor.dynamic.preparation import PreparationService
from confia_lean_auditor.dynamic.provider import OpenAIPreparationProvider, ProviderFailure
from confia_lean_auditor.dynamic.models import PreparationRequest, SuggestedRubric
from confia_lean_auditor.dynamic.preparation_models import PreparationProposal


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def deny(*args, **kwargs):
        pytest.fail("Real network is forbidden in incident recovery tests")
    monkeypatch.setattr(socket.socket, "connect", deny)
    monkeypatch.setattr(socket, "create_connection", deny)


@pytest.fixture
def incident(tmp_path, monkeypatch):
    gate, state = synthetic_gate(tmp_path)
    gate = authorize(gate, state)
    for call in range(3, 127):
        schema = "SuggestedRubric" if call == 126 else "PreparationProposal"
        gate.record(kind="reserved", call=call, group="preparation", model="gpt-4.1",
                    schema_name=schema, reserved_usd="0.28", max_output_tokens=10000)
        gate.record(kind="response", call=call, group="preparation", model="gpt-4.1",
                    schema_name=schema, http_status=200, max_output_tokens=10000,
                    status="incomplete" if call == 126 else "completed",
                    **(dict(response_id="resp_synthetic_125") if call == 125 else {}),
                    **(dict(incomplete_reason="max_output_tokens", input_tokens=4254,
                            output_tokens=0, reasoning_tokens=0, total_tokens=4254) if call == 126 else {}))
    gate.record(kind="halted", call=126, error_type="DemoBudgetError", failure_kind="provider_incomplete")
    gate = live.LiveBudget(gate.folder)
    store = DynamicStore(tmp_path / "dynamic")
    first = True
    def identifier():
        nonlocal first
        if first:
            first = False
            return SimpleNamespace(hex=live.INCIDENT_126_PROBLEM[4:])
        return uuid4()
    with monkeypatch.context() as patch:
        patch.setattr(store_module, "uuid4", identifier)
        doc = create(store)
    class SourceProvider(ControlledProvider):
        def generate(self, *args):
            value, provenance = super().generate(*args)
            return value, provenance.model_copy(update=dict(response_id="resp_synthetic_125"))
    doc = prepare(store, doc, SourceProvider())
    doc = prepare(store, doc, ControlledProvider(failure="prepare"))
    assert doc["preparation_history"][0]["effective_status"] == "SUPERSEDED"
    assert doc["current_preparation"]["status"] == "FAILED"
    return gate, store, doc


def install_provider(monkeypatch, gate, failure=None, failure_schema="SuggestedRubric"):
    calls = []
    values = dict(PreparationProposal=proposal(), SuggestedRubric=suggestion(),
                  SemanticReview=ControlledProvider().review)
    def transport(request):
        body = json.loads(request.content)
        schema = body["text"]["format"]["name"]
        calls.append(schema)
        assert body["max_output_tokens"] == 10000 and body["model"] == "gpt-4.1"
        if schema == failure_schema and failure == "timeout":
            raise httpx.ReadTimeout("synthetic", request=request)
        if schema == failure_schema and failure == "interrupt":
            raise KeyboardInterrupt()
        payload = dict(id="resp_synthetic", model="gpt-4.1", object="response", created_at=1,
                       status="completed", usage=dict(input_tokens=10, output_tokens=10, total_tokens=20),
                       output=[dict(type="message", id="msg_synthetic", role="assistant", status="completed",
                                    content=[dict(type="output_text", text=json.dumps(values[schema]), annotations=[])])])
        if schema == failure_schema:
            if failure == "incomplete":
                payload.update(status="incomplete", incomplete_details=dict(reason="max_output_tokens"), output=[],
                               usage=dict(input_tokens=4254, output_tokens=0, total_tokens=4254))
            elif failure == "invalid":
                payload["output"][0]["content"][0]["text"] = "{}"
            elif failure == "refusal":
                payload["output"][0]["content"] = [dict(type="refusal", refusal="synthetic refusal")]
            elif failure == "http":
                return httpx.Response(429, json=dict(error=dict(type="rate_limit_error")))
        return httpx.Response(200, json=payload)
    real_openai = openai.OpenAI
    def client(**kwargs):
        assert kwargs["max_retries"] == 0
        return real_openai(**kwargs, http_client=httpx.Client(transport=httpx.MockTransport(transport)))
    monkeypatch.setattr(openai, "OpenAI", client)
    original_send = httpx.Client.send
    monkeypatch.setattr(httpx.Client, "send", lambda client, request, **kw:
                        gate.send(original_send, client, request, **kw))
    generate = OpenAIPreparationProvider.generate
    monkeypatch.setattr(OpenAIPreparationProvider, "generate", lambda provider, op, payload, typ:
                        gate.observe_preparation(generate, provider, op, payload, typ))
    monkeypatch.setenv("OPENAI_API_KEY", "offline-fixture")
    monkeypatch.setenv("CONFIA_DYNAMIC_LLM_ENABLED", "1")
    monkeypatch.setenv("CONFIA_DYNAMIC_MODEL", "gpt-4.1")
    monkeypatch.delenv("CONFIA_DYNAMIC_REASONING_EFFORT", raising=False)
    return calls


def start(store, doc):
    return PreparationService(store).start(live.INCIDENT_126_PROBLEM,
        PreparationRequest(expected_revision=doc["revision"], reason="Authorized incident 126"), ACTOR)


def test_success_preserves_all_history_and_limits(incident, monkeypatch):
    gate, store, doc = incident
    history = {p: p.read_bytes() for p in store.root.rglob("*.json")}
    ledger = gate.ledger.read_bytes()
    reserve = gate.reserved
    plan = live.incident_126_plan(store.root.parent)
    assert gate.ledger.read_bytes() == ledger
    gate.authorize_incident_126(plan)
    calls = install_provider(monkeypatch, gate)
    doc = start(store, doc)
    assert doc["current_preparation"]["preparation_version"] == 3
    assert doc["current_preparation"]["status"] in {"READY_FOR_REVIEW", "REVIEW_REQUIRED"}
    assert calls == ["PreparationProposal"]  # Explicit teacher action is needed for the rubric.
    doc = suggest(store, doc, OpenAIPreparationProvider())
    assert calls == list(live.RUBRIC_TRIAL_SCHEMAS)
    assert doc["rubrics"][-1]["status"] == "DRAFT_AI" and not doc["approvals"]
    assert doc["preparation_history"][0]["effective_status"] == "SUPERSEDED"
    assert all(p.read_bytes() == raw for p, raw in history.items())
    assert gate.ledger.read_bytes().startswith(ledger)
    state = gate._state()
    assert state["halted"] and state["trial"]["closed"] and state["calls"] == 129
    assert state["reserved"] == reserve + live.Decimal("0.84")
    assert state["cap_usd"] == live.Decimal("100.00") and state["max_calls"] == 400
    with pytest.raises(live.DemoBudgetError):
        gate.send(lambda *_a, **_kw: pytest.fail("extra call"), None, None)
    with pytest.raises(live.DemoBudgetError):
        gate.authorize_incident_126(plan)


@pytest.mark.parametrize("failure", ["incomplete", "timeout", "invalid", "refusal", "http"])
@pytest.mark.parametrize("schema", ["PreparationProposal", "SuggestedRubric", "SemanticReview"])
def test_failure_stops_without_retry(incident, monkeypatch, failure, schema):
    gate, store, doc = incident
    gate.authorize_incident_126(live.incident_126_plan(store.root.parent))
    calls = install_provider(monkeypatch, gate, failure, schema)
    doc = start(store, doc)
    if schema == "PreparationProposal":
        assert doc["current_preparation"]["status"] == "FAILED"
    else:
        with pytest.raises(ProviderFailure):
            suggest(store, doc, OpenAIPreparationProvider())
    assert calls == list(live.RUBRIC_TRIAL_SCHEMAS[:live.RUBRIC_TRIAL_SCHEMAS.index(schema) + 1])
    state = gate._state()
    assert state["halted"] and state["trial"]["closed"]
    if failure == "incomplete":
        assert state["halt"]["failure_kind"] == "provider_incomplete"
        assert state["response"]["output_tokens"] == 0
    with pytest.raises(live.DemoBudgetError):
        gate.send(lambda *_a, **_kw: pytest.fail("retry"), None, None)
    with pytest.raises(live.DemoBudgetError):
        live.incident_126_plan(store.root.parent)


@pytest.mark.parametrize("field,value", [
    ("expected_ledger_sha256", "a" * 64), ("halt_sha256", "b" * 64),
    ("document_sha256", "c" * 64), ("document_revision", 999),
    ("statement_payload_sha256", "d" * 64), ("code_content_sha256", "e" * 64),
    ("problem_id", "dyn_" + "f" * 32), ("incident_call", 125),
    ("max_requests", 4), ("max_output_tokens", 20000), ("model", "gpt-6.1-sol"),
    ("reserved_usd", "1.68"), ("uncertainty", "resolved"),
    ("source_preparation_id", "dprep_" + "a" * 32),
])
def test_invalid_authorization_has_no_writes(incident, field, value):
    gate, store, _ = incident
    plan = live.incident_126_plan(store.root.parent)
    plan[field] = value
    before = gate.ledger.read_bytes()
    with pytest.raises(live.DemoBudgetError):
        gate.authorize_incident_126(plan)
    assert gate.ledger.read_bytes() == before


@pytest.mark.parametrize("step", [0, 1, 2])
def test_restart_does_not_restore_or_renew_permission(incident, monkeypatch, step):
    gate, store, doc = incident
    plan = live.incident_126_plan(store.root.parent)
    gate.authorize_incident_126(plan)
    calls = install_provider(monkeypatch, gate)
    if step:
        doc = start(store, doc)
    if step == 2:
        OpenAIPreparationProvider().generate("rubric", dict(statement=doc["statements"][-1],
            preparation=doc["current_preparation"]["proposal"]), SuggestedRubric)
    restarted = live.LiveBudget(gate.folder)
    before = gate.ledger.read_bytes()
    with pytest.raises(live.DemoBudgetError):
        restarted.send(lambda *_a, **_kw: pytest.fail("restart transport"), None, None)
    with pytest.raises(live.DemoBudgetError):
        restarted.authorize_incident_126(plan)
    assert gate.ledger.read_bytes() == before and len(calls) == step


def test_crash_after_durable_reservation_cannot_resume(incident):
    gate, store, _ = incident
    plan = live.incident_126_plan(store.root.parent)
    ident = gate.authorize_incident_126(plan)
    gate.record(kind="reserved", call=127, group="preparation", model="gpt-4.1",
                schema_name="PreparationProposal", max_output_tokens=10000,
                reserved_usd="0.28", trial_authorization_id=ident)
    restarted = live.LiveBudget(gate.folder)
    state = restarted._state()
    assert state["pending"] == 127 and state["trial"]["awaiting"] == 127
    assert state["halted"] and state["calls"] == 127
    with pytest.raises(live.DemoBudgetError):
        restarted.send(lambda *_a, **_kw: pytest.fail("duplicate paid request"), None, None)
    with pytest.raises(live.DemoBudgetError):
        restarted.authorize_incident_126(plan)


@pytest.mark.parametrize("mutation", ["code", "statement", "STOP"])
def test_change_after_authorization_blocks_transport(incident, monkeypatch, mutation):
    gate, store, doc = incident
    gate.authorize_incident_126(live.incident_126_plan(store.root.parent))
    calls = install_provider(monkeypatch, gate)
    if mutation == "code":
        monkeypatch.setattr(live, "runtime_code_fingerprint", lambda: "a" * 64)
    elif mutation == "STOP":
        (gate.folder / "STOP").touch()
    else:
        from confia_lean_auditor.dynamic.models import CreateStatement
        doc = store.statement(live.INCIDENT_126_PROBLEM,
            CreateStatement(expected_revision=doc["revision"], statement="Changed math: x+1=0", max_score=10), ACTOR)
    assert start(store, doc)["current_preparation"]["status"] == "FAILED"
    assert calls == [] and gate.calls == 126 and gate._state()["trial"]["closed"]


def test_transport_without_observer_or_authorization_is_blocked(incident):
    gate, store, doc = incident
    with pytest.raises(live.DemoBudgetError):
        gate.send(lambda *_a, **_kw: pytest.fail("unauthorized transport"), None, None)
    gate.authorize_incident_126(live.incident_126_plan(store.root.parent))
    request = httpx.Request("POST", "https://api.openai.com/v1/responses", json=dict(
        model="gpt-4.1", store=False, max_output_tokens=10000,
        input=[dict(role="system", content="synthetic"),
               dict(role="user", content=json.dumps(dict(statement=doc["statements"][-1])))],
        text=dict(format=dict(name="PreparationProposal"))))
    with pytest.raises(live.DemoBudgetError):
        gate.send(lambda *_a, **_kw: pytest.fail("unobserved transport"), None, request)
    assert gate.calls == 126 and gate._state()["trial"]["closed"]


@pytest.mark.parametrize("field,value", [("incident_call", 125), ("max_requests", 4),
    ("problem_id", "dyn_" + "b" * 32), ("schemas", ["SuggestedRubric"]), ("model", "gpt-other")])
def test_replay_rejects_forged_recovery_event(incident, field, value):
    gate, store, _ = incident
    event = dict(live.incident_126_plan(store.root.parent), kind="incident_126_authorized", authorization_id="a"*64)
    event[field] = value
    with pytest.raises(live.DemoBudgetError):
        live.read_ledger(gate.ledger.read_bytes() + (json.dumps(event) + "\n").encode())


def test_interrupted_transport_consumes_reservation(incident, monkeypatch):
    gate, store, doc = incident
    gate.authorize_incident_126(live.incident_126_plan(store.root.parent))
    calls = install_provider(monkeypatch, gate, "interrupt", "PreparationProposal")
    with pytest.raises(KeyboardInterrupt):
        start(store, doc)
    state = gate._state()
    assert len(calls) == 1 and state["calls"] == 127
    assert state["halted"] and state["trial"]["closed"]
    assert live.LiveBudget(gate.folder).halted


def test_stop_and_stale_snapshot_block_authorization(incident):
    gate, store, doc = incident
    plan = live.incident_126_plan(store.root.parent)
    before = gate.ledger.read_bytes()
    stop = gate.folder / "STOP"
    stop.touch()
    with pytest.raises(live.DemoBudgetError):
        gate.authorize_incident_126(plan)
    stop.unlink()
    prepare(store, doc, ControlledProvider(failure="prepare"))
    with pytest.raises(live.DemoBudgetError):
        gate.authorize_incident_126(plan)
    assert gate.ledger.read_bytes() == before


def test_new_statement_cannot_be_reauthorized_as_incident_math(incident):
    gate, store, doc = incident
    from confia_lean_auditor.dynamic.models import CreateStatement
    doc = store.statement(live.INCIDENT_126_PROBLEM,
        CreateStatement(expected_revision=doc["revision"], statement="x+1=0", max_score=10), ACTOR)
    prepare(store, doc, ControlledProvider(failure="prepare"))
    before = gate.ledger.read_bytes()
    with pytest.raises(live.DemoBudgetError, match="chamada 125"):
        live.incident_126_plan(store.root.parent)
    assert gate.ledger.read_bytes() == before


def test_superseded_content_cannot_supply_rubric(incident, monkeypatch):
    gate, store, doc = incident
    gate.authorize_incident_126(live.incident_126_plan(store.root.parent))
    calls = install_provider(monkeypatch, gate)
    start(store, doc)
    with pytest.raises(live.DemoBudgetError):
        gate.observe_preparation(lambda *_: pytest.fail("unexpected provider"), None,
                                 "rubric", {"preparation": {"old": True}}, SuggestedRubric)
    assert calls == ["PreparationProposal"] and gate._state()["trial"]["closed"]


def test_failure_before_transport_closes_permit(incident):
    gate, store, _ = incident
    gate.authorize_incident_126(live.incident_126_plan(store.root.parent))
    def fail(*_):
        raise ValueError("synthetic local failure")
    with pytest.raises(ValueError):
        gate.observe_preparation(fail, None, "prepare", {}, PreparationProposal)
    assert gate._state()["trial"]["closed"] and gate.calls == 126


def test_zero_is_not_synthesized_by_metadata_extraction():
    assert "output_tokens" not in live.selected_metadata({"usage": {}})
    assert live.selected_metadata({"usage": {"output_tokens": 0}})["output_tokens"] == 0
    assert "output_tokens" not in live.selected_metadata({"usage": {"output_tokens": "0"}})


@pytest.mark.parametrize("args", [
    ["--authorize-incident-126", "missing.json"],
    ["--serve", "--authorize-incident-126", "missing.json", "--offline"],
    ["--serve", "--authorize-incident-126", "missing.json", "--authorize-operational-live"],
    ["--serve", "--authorize-incident-126", "missing.json", "--authorize-rubric-trial"],
    ["--serve", "--authorize-incident-126", "missing.json", "--preparation-contract", "draft-v1"],
])
def test_cli_rejects_before_configuration(monkeypatch, args):
    import sys
    monkeypatch.setattr(sys, "argv", ["launcher"] + args)
    monkeypatch.setattr(live, "configure", lambda: pytest.fail("must reject before configuration"))
    with pytest.raises(SystemExit) as error:
        live.main()
    assert error.value.code == 2
