"""Synthetic 126 -> 127/128 -> explicit bounded operational recovery only."""
from copy import deepcopy
import json
import sys

import httpx
import pytest

from test_live_126_recovery import incident, no_network, install_provider, start
from test_dynamic_dy2 import suggest, ACTOR
from test_teacher_operational_live import mod as live
from confia_lean_auditor.dynamic.provider import OpenAIPreparationProvider, ProviderFailure


@pytest.fixture
def incident128(incident, monkeypatch):
    gate, store, doc = incident
    gate.authorize_incident_126(live.incident_126_plan(store.root.parent))
    with monkeypatch.context() as patch:
        calls = install_provider(patch, gate, 'incomplete')
        doc = start(store, doc)
        assert doc['current_preparation']['status'] != 'FAILED', (doc['current_preparation']['failure_code'], gate._state()['records'][-4:])
        with pytest.raises(ProviderFailure):
            suggest(store, doc, OpenAIPreparationProvider())
    doc = store.get(live.INCIDENT_126_PROBLEM, ACTOR)
    assert calls == ['PreparationProposal', 'SuggestedRubric']
    assert gate._state()['calls'] == 128 and gate._state()['trial']['closed']
    assert doc['current_preparation']['status'] == 'REVIEW_REQUIRED'
    return live.LiveBudget(gate.folder), store, doc


def request():
    return httpx.Request('POST', 'https://api.openai.com/v1/responses', json=dict(
        model='gpt-6.1-sol', store=False, max_output_tokens=4000, reasoning={'effort':'medium'},
        input=[dict(role='system', content='offline'), dict(role='user', content='{}')],
        text={'format':dict(type='json_schema', name='rubric_decision', schema={'type':'object'})}))


def completed(client, req, **kw):
    return httpx.Response(200, request=req, json=dict(status='completed', model='gpt-6.1-sol', id='resp_offline'))


def test_valid_recovery_reuses_current_preparation_without_mutating_snapshots(incident128, monkeypatch):
    gate, store, doc = incident128
    previous = gate.ledger.read_bytes()
    snapshots = {p:p.read_bytes() for p in store.root.rglob('*.json')}
    plan = live.operational_recovery_plan(store.root.parent, 2)
    assert gate.ledger.read_bytes() == previous
    gate.authorize_operational_recovery(plan)
    assert gate.ledger.read_bytes().startswith(previous)
    with monkeypatch.context() as patch:
        calls = install_provider(patch, gate)
        result = suggest(store, doc, OpenAIPreparationProvider())
    assert calls == ['SuggestedRubric', 'SemanticReview']
    assert result['current_preparation']['preparation_id'] == doc['current_preparation']['preparation_id']
    assert result['rubrics'][-1]['status'] == 'DRAFT_AI' and not result['approvals']
    assert all(p.read_bytes() == b for p,b in snapshots.items())
    state = gate._state()
    assert str(state['cap_usd']) == plan['cap_usd']
    assert state['max_calls'] == plan['max_calls'] == 400 and state['calls'] == 130
    with pytest.raises(live.DemoBudgetError):
        gate.send(lambda *a, **kw: pytest.fail('Window exceeded'), object(), request())
    assert gate._state()['halt']['failure_kind'] == 'operational_window_exhausted'
    assert gate._state()['calls'] == 130


@pytest.mark.parametrize('field,value', [('expected_ledger_sha256','0'*64), ('halt_sha256','0'*64),
    ('document_sha256','0'*64), ('code_content_sha256','0'*64), ('current_preparation_id','old'),
    ('problem_id','dyn_'+'0'*32), ('cap_usd','101.00'), ('max_calls',401),
    ('max_requests',41), ('rubric_schema_version','SuggestedRubric.v1'), ('uncertainty','resolved')])
def test_invalid_consent_cannot_modify_history(incident128, field, value):
    gate, store, _ = incident128
    plan = live.operational_recovery_plan(store.root.parent, 2)
    before = gate.ledger.read_bytes()
    plan[field] = value
    with pytest.raises(live.DemoBudgetError): gate.authorize_operational_recovery(plan)
    assert gate.ledger.read_bytes() == before


def test_restart_never_restores_permission_and_old_plan_is_spent(incident128):
    gate, store, _ = incident128
    plan = live.operational_recovery_plan(store.root.parent, 2)
    gate.authorize_operational_recovery(plan)
    gate.send(completed, object(), request())
    restarted = live.LiveBudget(gate.folder)
    before = gate.ledger.read_bytes()
    with pytest.raises(live.DemoBudgetError): restarted.send(lambda *a, **kw: pytest.fail(), object(), request())
    with pytest.raises(live.DemoBudgetError): restarted.authorize_operational_recovery(plan)
    assert restarted.ledger.read_bytes() == before
    # A new explicit plan can replace an interrupted session; it invalidates the old process by CAS.
    renewed = live.operational_recovery_plan(store.root.parent, 1)
    restarted.authorize_operational_recovery(renewed)
    with pytest.raises(live.DemoBudgetError): gate.send(lambda *a, **kw: pytest.fail(), object(), request())
    restarted.send(completed, object(), request())
    assert restarted.calls == 130


def test_incomplete_rehalts_without_retry_and_refusal_is_not_recoverable(incident128):
    gate, store, _ = incident128
    gate.authorize_operational_recovery(live.operational_recovery_plan(store.root.parent, 4))
    sent = []
    def incomplete(client, req, **kw):
        sent.append(req)
        return httpx.Response(200, request=req, json=dict(status='incomplete', incomplete_details={'reason':'max_output_tokens'},
            output=[], usage={'output_tokens':0}, model='gpt-6.1-sol'))
    for _ in range(2):
        with pytest.raises(live.DemoBudgetError): gate.send(incomplete, object(), request())
    assert len(sent) == 1 and gate.calls == 129 and gate.halted
    assert live.operational_recovery_plan(store.root.parent, 1)['starting_calls'] == 129
    gate.record(kind='halted', call=129, failure_kind='provider_refusal', error_type='ProviderFailure')
    with pytest.raises(live.DemoBudgetError): live.operational_recovery_plan(store.root.parent, 1)


def test_stop_and_inflight_crash_fail_closed(incident128):
    gate, store, _ = incident128
    plan = live.operational_recovery_plan(store.root.parent, 2)
    (gate.folder/'STOP').write_text('synthetic stop')
    with pytest.raises(live.DemoBudgetError): gate.authorize_operational_recovery(plan)
    (gate.folder/'STOP').unlink()
    gate.authorize_operational_recovery(plan)
    def crash(*a, **kw): raise KeyboardInterrupt()
    with pytest.raises(KeyboardInterrupt): gate.send(crash, object(), request())
    assert gate._state()['pending'] == 129
    before = gate.ledger.read_bytes()
    with pytest.raises(live.DemoBudgetError): gate.send(completed, object(), request())
    assert gate.ledger.read_bytes() == before and gate.calls == 129
    with pytest.raises(live.DemoBudgetError): live.operational_recovery_plan(store.root.parent, 1)
    with pytest.raises(live.DemoBudgetError): live.LiveBudget(gate.folder).send(completed, object(), request())


def test_replay_rejects_unbound_reservation(incident128):
    gate, store, _ = incident128
    gate.authorize_operational_recovery(live.operational_recovery_plan(store.root.parent, 1))
    gate.send(completed, object(), request())
    rows = gate._state()['records']
    altered = deepcopy(rows)
    next(r for r in altered if r['kind']=='reserved' and r['call']==129).pop('recovery_authorization_id')
    with pytest.raises(live.DemoBudgetError): live.read_ledger(('\n'.join(json.dumps(r, ensure_ascii=False, sort_keys=True) for r in altered)+'\n').encode())


def test_plan_cli_is_read_only_and_does_not_configure_account_or_server(incident128, monkeypatch, capsys):
    gate, store, _ = incident128
    before = {p:p.read_bytes() for p in store.root.parent.rglob('*') if p.is_file()}
    monkeypatch.setattr(live, 'DATA', store.root.parent)
    monkeypatch.setattr(live, 'configure', lambda **kw: pytest.fail('Read-only plan must not configure LIVE'))
    monkeypatch.setattr(live, 'account', lambda: pytest.fail('Read-only plan must not touch account'))
    monkeypatch.setattr(sys, 'argv', ['live', '--recovery-plan', '2'])
    live.main()
    assert json.loads(capsys.readouterr().out) == live.operational_recovery_plan(store.root.parent, 2)
    assert all(p.read_bytes() == b for p,b in before.items())
    assert {p for p in store.root.parent.rglob('*') if p.is_file()} == set(before)


@pytest.mark.parametrize('args', [
    ['--recovery-plan','2','--serve'],
    ['--recovery-plan','2','--offline'],
    ['--recovery-plan','2','--authorize-operational-recovery','missing.json'],
    ['--authorize-operational-recovery','missing.json'],
    ['--authorize-operational-recovery','missing.json','--serve','--authorize-operational-live'],
    ['--authorize-operational-recovery','missing.json','--serve','--authorize-incident-126','other.json'],
])
def test_cli_rejects_implicit_or_combined_authorization(monkeypatch, args):
    monkeypatch.setattr(live, 'configure', lambda **kw: pytest.fail('No LIVE configuration authorized'))
    monkeypatch.setattr(live, 'account', lambda: pytest.fail('No account write authorized'))
    monkeypatch.setattr(sys, 'argv', ['live', *args])
    with pytest.raises(SystemExit) as error: live.main()
    assert error.value.code == 2
