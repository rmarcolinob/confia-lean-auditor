"""No API calls: one consented Semantic B window after a completed P5 draft failure."""
from pathlib import Path
import hashlib
import json
import runpy
from decimal import Decimal

import pytest

ROOT = Path(__file__).resolve().parents[1]
L = runpy.run_path(str(ROOT / "scripts" / "run_teacher_direct_live.py"))
PID = "TME2026P5"
SOLUTION = "[a]\n3 + 3 + 3 + 2 = 11; produto 54.\n"
STATEMENT = "Encontre a pontuação máxima das listas de soma 11."


class FakeRequest:
    method = "POST"
    url = "https://api.openai.com/v1/responses"

    def __init__(self, body):
        self.raw = json.dumps(body, ensure_ascii=False).encode()

    def read(self):
        return self.raw


class FakeResponse:
    status_code = 200
    headers = {}

    def __init__(self, schema="rubric_decision", status="completed"):
        self.content = json.dumps({
            "id": "resp_synthetic", "status": status,
            "model": "gpt-6.1-sol",
            "usage": {"input_tokens": 80, "output_tokens": 30},
        }).encode()

    def read(self):
        return self.content


def semantic_request(*, pid=PID, item="a", cid="a.candidate", solution=SOLUTION,
                     statement=STATEMENT, format="rubric_decision", model="gpt-6.1-sol"):
    payload = dict(rubric=dict(problem_id=pid), criterion=dict(id=cid),
                   evidence_requirement=dict(item_id=item),
                   accepted_item_evidence=[dict(item_id=item, source_text=solution)],
                   solution=solution, statement=statement)
    body = dict(model=model, store=False, max_output_tokens=4000,
                input=[dict(role="system", content="Synthetic"),
                       dict(role="user", content=json.dumps(payload, ensure_ascii=False))],
                text=dict(format=dict(type="json_schema", name=format, strict=True)),
                reasoning=dict(effort="medium"))
    return FakeRequest(body), payload


def halted_gate(tmp_path):
    gate = L["LiveBudget"](tmp_path)
    gate.record(kind="reserved", call=1, group="preparation", model="gpt-4.1",
                schema_name="PreparationProposal", reserved_usd="0.28",
                max_output_tokens=10000)
    gate.record(kind="response", call=1, group="preparation", model="gpt-4.1",
                schema_name="PreparationProposal", status="completed", http_status=200)
    gate.record(kind="halted", call=1, error_type="ProviderFailure",
                failure_kind="content_validation_error")
    return L["LiveBudget"](tmp_path)


def authorize(gate, max_requests=3, **kw):
    state = L["read_ledger"](gate.ledger.read_bytes())
    args = dict(expected_ledger_sha256=state["ledger_sha256"],
                expected_halt_sha256=state["halt_sha256"], max_requests=max_requests)
    args.update(kw)
    return gate.authorize_specialized_semantic(**args)


def send_one(gate, *, cid="a.candidate", request_kwargs=None, result=None, expect_transport=True):
    request, payload = semantic_request(**({"cid": cid} | (request_kwargs or {})))
    calls = []

    def original(_client, _req, **kw):
        calls.append(_req)
        return FakeResponse()

    def producer(_provider, _request):
        gate.send(original, object(), request)
        return result if result is not None else {
            "decision": "met", "justification": "Evidence in the submitted line",
            "quotes": ["produto 54"]}

    try:
        out = gate.observe_semantic(producer, object(), payload)
    except Exception:
        if not expect_transport:
            assert not calls
        raise
    assert calls
    return out


def test_authorized_only_p5a_and_three_calls_then_halted(tmp_path):
    gate = halted_gate(tmp_path)
    original = gate.ledger.read_bytes()
    permit = authorize(gate)
    assert gate.ledger.read_bytes().startswith(original)
    for cid in ("a.candidate", "a.product", "a.structural_max"):
        send_one(gate, cid=cid)
    state = L["read_ledger"](gate.ledger.read_bytes())
    assert state["calls"] == 4
    assert state["reserved"] == Decimal("1.15")
    assert state["semantic_trial"]["closed"]
    assert state["semantic_trial"]["next"] == 3
    assert state["halt"]["failure_kind"] == "semantic_trial_complete"
    assert state["semantic_trial"]["event"]["authorization_id"] == permit
    frozen = gate.ledger.read_bytes()
    with pytest.raises(L["DemoBudgetError"]):
        send_one(gate, expect_transport=False)
    assert gate.ledger.read_bytes() == frozen
    with pytest.raises(L["DemoBudgetError"]):
        authorize(L["LiveBudget"](tmp_path))


@pytest.mark.parametrize("request_kwargs", [
    dict(pid="ITA2025Q4"), dict(item="b"), dict(cid="b.candidate"),
    dict(format="dynamic_credit_decision"), dict(model="gpt-4.1"),
])
def test_wrong_target_blocks_before_transport(tmp_path, request_kwargs):
    gate = halted_gate(tmp_path)
    authorize(gate)
    with pytest.raises(L["DemoBudgetError"]):
        send_one(gate, request_kwargs=request_kwargs, expect_transport=False)
    state = L["read_ledger"](gate.ledger.read_bytes())
    assert state["calls"] == 1 and state["halted"]
    assert state["semantic_trial"]["closed"]


@pytest.mark.parametrize("mutated", [
    dict(solution="[a] changed"), dict(statement="different statement"),
])
def test_next_opinion_must_have_exact_same_original_source(tmp_path, mutated):
    gate = halted_gate(tmp_path)
    authorize(gate)
    send_one(gate)
    with pytest.raises(L["DemoBudgetError"]):
        send_one(gate, request_kwargs=mutated, expect_transport=False)
    state = L["read_ledger"](gate.ledger.read_bytes())
    assert state["calls"] == 2 and state["semantic_trial"]["closed"]


def test_invalid_answer_halts_before_second_call(tmp_path):
    gate = halted_gate(tmp_path)
    authorize(gate)
    with pytest.raises(L["DemoBudgetError"]):
        send_one(gate, result={"decision":"met", "justification":"invented", "quotes":["not in source"]})
    state = L["read_ledger"](gate.ledger.read_bytes())
    assert state["calls"] == 2
    assert state["semantic_trial"]["closed"]
    assert state["halt"]["failure_kind"] == "semantic_trial_rejected"


def test_restart_does_not_reactivate_open_permission(tmp_path):
    gate = halted_gate(tmp_path)
    authorize(gate)
    send_one(gate)
    before = gate.ledger.read_bytes()
    new = L["LiveBudget"](tmp_path)
    with pytest.raises(L["DemoBudgetError"]):
        send_one(new, expect_transport=False)
    assert new.ledger.read_bytes() == before


@pytest.mark.parametrize("count", [0, 4, True])
def test_invalid_number_of_calls_does_not_write(tmp_path, count):
    gate = halted_gate(tmp_path)
    before = gate.ledger.read_bytes()
    with pytest.raises(L["DemoBudgetError"]):
        authorize(gate, max_requests=count)
    assert gate.ledger.read_bytes() == before


def test_too_little_budget_no_event_or_calls(tmp_path):
    gate = halted_gate(tmp_path)
    gate.cap_usd = gate.reserved + Decimal("0.58")
    with pytest.raises(L["DemoBudgetError"]):
        authorize(gate)
    assert gate.calls == 1 and gate.halted


def test_precondition_exact_snapshot_and_stop(tmp_path):
    gate = halted_gate(tmp_path)
    before = gate.ledger.read_bytes()
    with pytest.raises(L["DemoBudgetError"]):
        authorize(gate, expected_halt_sha256="f"*64)
    with pytest.raises(L["DemoBudgetError"]):
        authorize(gate, expected_ledger_sha256="f"*64)
    assert gate.ledger.read_bytes() == before
    (tmp_path / "STOP").touch()
    with pytest.raises(L["DemoBudgetError"]):
        authorize(gate)
    assert gate.ledger.read_bytes() == before


def test_historical_events_unchanged_and_no_content_in_ledger(tmp_path):
    gate = halted_gate(tmp_path)
    before = gate.ledger.read_bytes()
    authorize(gate)
    send_one(gate)
    text = gate.ledger.read_text()
    assert gate.ledger.read_bytes().startswith(before)
    assert "produto 54" not in text and STATEMENT not in text and "source_text" not in text
    assert len(L["read_ledger"](gate.ledger.read_bytes())["semantic_trial"]["source_sha256"])==64


def test_no_semantic_auth_flag_leaves_launcher_halted(tmp_path):
    gate = halted_gate(tmp_path)
    with pytest.raises(L["DemoBudgetError"]):
        send_one(gate,expect_transport=False)


def test_response_without_validation_prevents_second_request(tmp_path):
    gate = halted_gate(tmp_path)
    authorize(gate)
    req,payload=semantic_request()
    gate.send(lambda *_a, **_kw:FakeResponse(),object(),req)
    with pytest.raises(L["DemoBudgetError"]):
        send_one(gate,expect_transport=False)
    state = L["read_ledger"](gate.ledger.read_bytes())
    assert state["semantic_trial"]["awaiting"] is not None
    assert state["calls"] == 2


def test_replay_of_117_calls_and_closed_rubric_trial_still_allows_only_new_narrow_authorization(tmp_path):
    # All writes below are to tmp_path only, never the operational ledger.
    gate=L['LiveBudget'](tmp_path)
    gate.record(kind='budget_extension',cap_usd='25.00',max_calls=100)
    gate.record(kind='dynamic_budget_extension',cap_usd='35.00',max_calls=140,previous_cap_usd='25.00')
    for n in range(1,116):
        semantic = n<=113
        gate.record(kind='reserved',call=n,group='semantic' if semantic else 'preparation',
                    model='gpt-6.1-sol' if semantic else 'gpt-4.1',
                    schema_name='rubric_decision' if semantic else 'PreparationProposal',
                    max_output_tokens=4000 if semantic else 10000,
                    reserved_usd='0.29' if semantic else '0.28')
        gate.record(kind='response',call=n,status='incomplete' if n==115 else 'completed',
                    http_status=200,schema_name='PreparationProposal' if not semantic else 'rubric_decision')
    gate.record(kind='halted',call=115,failure_kind='provider_incomplete',error_type='DemoBudgetError')
    gate = L['LiveBudget'](tmp_path)
    current = L['read_ledger'](gate.ledger.read_bytes())
    assert current['calls']==115 and current['reserved']==Decimal('33.33')
    gate.authorize_preparation_diagnostic(expected_ledger_sha256=current['ledger_sha256'],
        expected_halt_sha256=current['halt_sha256'],acknowledge_unknown_reason=True)
    req=FakeRequest(dict(model='gpt-4.1',store=False,max_output_tokens=10000,
        input=[dict(role='system',content='synthetic'),dict(role='user',content='{}')],
        text=dict(format=dict(name='PreparationProposal',type='json_schema',strict=True))))
    def producer(*_args):
        gate.send(lambda *_a,**_k:FakeResponse(),object(),req)
        return 'validated','synthetic'
    gate.observe_preparation(producer,None,'prepare',{},object)
    s=L['read_ledger'](gate.ledger.read_bytes());assert s['calls']==116 and s['reserved']==Decimal('33.61')
    # Synthetic old-format rubric trial, consumed by call 117 and closed after invalid content.
    gate.authorize_rubric_trial(expected_ledger_sha256=s['ledger_sha256'],
        expected_halt_sha256=s['halt_sha256'],problem_id='dyn_'+'a'*32,
        statement_payload_sha256='a'*64)
    s=L['read_ledger'](gate.ledger.read_bytes())
    trial_id=s['trial']['event']['authorization_id']
    gate.record(kind='reserved',call=117,group='preparation',model='gpt-4.1',
        schema_name='PreparationProposal',max_output_tokens=10000,reserved_usd='0.28',
        trial_authorization_id=trial_id)
    gate.record(kind='response',call=117,status='completed',http_status=200,
        schema_name='PreparationProposal')
    gate.record(kind='halted',call=117,error_type='ProviderFailure',failure_kind='content_validation_error')
    restored=L['LiveBudget'](tmp_path)
    assert restored.calls==117 and restored.reserved==Decimal('33.89')
    s=L['read_ledger'](restored.ledger.read_bytes())
    assert s['trial']['closed']
    authorize(restored)
    for cid in ('a.candidate','a.product','a.structural_max'):
        send_one(restored,cid=cid)
    state=L['read_ledger'](restored.ledger.read_bytes())
    assert state['calls']==120 and state['reserved']==Decimal('34.76')
    assert state['halt']['failure_kind']=='semantic_trial_complete'


def test_earlier_incomplete_incident_not_eligible_for_semantic_exception(tmp_path):
    gate = L['LiveBudget'](tmp_path)
    gate.record(kind='reserved',call=1,group='preparation',model='gpt-4.1',
                schema_name='PreparationProposal',max_output_tokens=10000,reserved_usd='0.28')
    gate.record(kind='response',call=1,group='preparation',schema_name='PreparationProposal',
                status='incomplete',http_status=200)
    gate.record(kind='halted',call=1,error_type='DemoBudgetError',failure_kind='provider_incomplete')
    gate = L['LiveBudget'](tmp_path)
    before = gate.ledger.read_bytes()
    with pytest.raises(L['DemoBudgetError']):
        authorize(gate)
    assert gate.ledger.read_bytes()==before


def test_invalid_cli_flags_deny_before_configuration(monkeypatch):
    import sys
    main = L['main']
    monkeypatch.setattr(sys,'argv',['launcher','--authorize-specialized-semantic',
                                   '--semantic-max-requests','3'])
    monkeypatch.setitem(main.__globals__,'configure',lambda:pytest.fail('configuration must not run'))
    with pytest.raises(SystemExit) as e:
        main()
    assert e.value.code==2


def test_occupied_port_rejects_before_configuration_or_ledger_write(monkeypatch):
    import sys
    main=L['main']
    class Socket:
        def __enter__(self): return self
        def __exit__(self,*_): pass
        def bind(self,_address): raise OSError('port busy')
    monkeypatch.setattr(sys,'argv',['launcher','--serve','--authorize-specialized-semantic',
        '--semantic-max-requests','3', '--expected-ledger-sha256','a'*64,
        '--expected-halt-sha256','b'*64])
    monkeypatch.setattr(main.__globals__['socket'],'socket',lambda *_: Socket())
    monkeypatch.setitem(main.__globals__,'configure',lambda:pytest.fail('configuration must not run'))
    with pytest.raises(SystemExit) as e:
        main()
    assert e.value.code==2
