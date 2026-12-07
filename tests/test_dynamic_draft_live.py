"""Offline gate regressions: synthetic ledgers, never the user's LIVE ledger.

A wire schema is not an authorization. Old events retain their original
PreparationProposal meaning; draft requires new source/code-bound consent.
"""
import json
import runpy
import socket
import sys
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace

import pytest

from test_teacher_direct_live_launcher import L, provider_response, preparation_request
from test_teacher_direct_rubric_trial import (
    PID, STATEMENT, diagnostic_completed, authorize_trial, send, trial_request,
)
from confia_lean_auditor.submissions.integrity import canonical_sha256


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def forbidden(*_args, **_kwargs):
        pytest.fail('A network call is forbidden in offline draft LIVE tests')
    for name in ('connect', 'connect_ex'):
        monkeypatch.setattr(socket.socket, name, forbidden)
    monkeypatch.setattr(socket, 'create_connection', forbidden)
    monkeypatch.setattr(socket, 'getaddrinfo', forbidden)


def closed_legacy_trial(folder):
    gate = diagnostic_completed(folder)
    authorize_trial(gate)
    with pytest.raises(ValueError):
        send(gate, 'PreparationProposal', fail_validation=True)
    state = L['read_ledger'](gate.ledger.read_bytes())
    assert state['trial']['closed']
    assert state['halt']['failure_kind'] == 'content_validation_error'
    return gate


def draft_authorization(gate, *, diagnostic=False, **updates):
    state = L['read_ledger'](gate.ledger.read_bytes())
    values = dict(expected_ledger_sha256=state['ledger_sha256'],
                  expected_halt_sha256=state['halt_sha256'],
                  preparation_contract='draft-v1', problem_id=PID,
                  statement_payload_sha256=canonical_sha256(STATEMENT))
    values.update(updates)
    method = gate.authorize_preparation_diagnostic if diagnostic else gate.authorize_rubric_trial
    return method(**values)


def diagnostic_report(folder):
    module = runpy.run_path(str(Path(__file__).parents[1] / 'scripts/diagnose_dynamic_live.py'))
    return module['budget_report'](folder)


def test_legacy_tuple_and_schema_meaning_are_not_replaced():
    assert L['RUBRIC_TRIAL_SCHEMAS'] == ('PreparationProposal', 'SuggestedRubric', 'SemanticReview')
    assert L['trial_schemas']('legacy') == L['RUBRIC_TRIAL_SCHEMAS']
    assert L['trial_schemas']('draft-v1') == ('PreparationDraft', 'SuggestedRubric', 'SemanticReview')
    assert L['event_contract']({}) == 'legacy'


@pytest.mark.parametrize('contract', [None, '', 'draft', True, [], 'DRAFT-V1'])
def test_invalid_contract_is_rejected(contract):
    with pytest.raises(L['DemoBudgetError']):
        L['preparation_schema'](contract)


def test_draft_is_classified_but_never_sent_without_narrow_permission(tmp_path):
    gate = L['LiveBudget'](tmp_path)
    request = preparation_request('PreparationDraft')
    assert gate.classify(request)[:3] == ('preparation', 'gpt-4.1', 10000)
    requests = []
    with pytest.raises(L['DemoBudgetError']):
        gate.send(lambda *_a, **_k: requests.append(1), None, request)
    assert not requests and gate.calls == 0
    assert gate.reserved == 0 and gate.halted


def test_old_unused_authorization_does_not_allow_draft(tmp_path):
    from test_teacher_direct_live_launcher import interrupted_gate, authorize
    gate = interrupted_gate(tmp_path)
    authorize(gate)
    count = gate.calls
    with pytest.raises(L['DemoBudgetError']):
        send(gate, 'PreparationDraft')
    assert gate.calls == count and gate.halted


def test_draft_trial_after_closed_failure_preserves_all_previous_bytes(tmp_path):
    gate = closed_legacy_trial(tmp_path)
    before = gate.ledger.read_bytes()
    calls, reserve, limits = gate.calls, gate.reserved, (gate.max_calls, gate.cap_usd)
    draft_authorization(gate)
    state = L['read_ledger'](gate.ledger.read_bytes())
    assert not state['trial']['closed'] and state['trial']['next'] == 0
    assert state['trial']['event']['preparation_contract'] == 'draft-v1'
    for schema in L['trial_schemas']('draft-v1'):
        send(gate, schema)
    state = L['read_ledger'](gate.ledger.read_bytes())
    assert gate.calls == calls + 3 and gate.reserved == reserve + Decimal('0.84')
    assert (gate.max_calls, gate.cap_usd) == limits
    assert gate.ledger.read_bytes().startswith(before)
    assert state['trial']['closed'] and state['halted'] and gate.halted
    assert state['halt']['failure_kind'] == 'rubric_trial_complete'
    frozen = gate.ledger.read_bytes()
    for instance in (gate, L['LiveBudget'](tmp_path)):
        with pytest.raises(L['DemoBudgetError']):
            send(instance, 'PreparationDraft')
        with pytest.raises(L['DemoBudgetError']):
            draft_authorization(instance)
    assert gate.ledger.read_bytes() == frozen


@pytest.mark.parametrize('schema', ['PreparationProposal', 'SuggestedRubric', 'SemanticReview', 'dynamic_credit_decision'])
def test_draft_permit_does_not_mean_any_preparation_schema(tmp_path, schema):
    gate = closed_legacy_trial(tmp_path)
    draft_authorization(gate)
    calls = gate.calls
    with pytest.raises(L['DemoBudgetError']):
        send(gate, schema)
    assert gate.calls == calls and gate.halted
    assert L['read_ledger'](gate.ledger.read_bytes())['trial']['closed']


@pytest.mark.parametrize('done', [0, 1, 2])
def test_restart_does_not_restore_remaining_draft_trial(tmp_path, done):
    gate = closed_legacy_trial(tmp_path)
    draft_authorization(gate)
    for schema in L['trial_schemas']('draft-v1')[:done]:
        send(gate, schema)
    before = gate.ledger.read_bytes()
    restarted = L['LiveBudget'](tmp_path)
    with pytest.raises(L['DemoBudgetError']):
        send(restarted, L['trial_schemas']('draft-v1')[done])
    with pytest.raises(L['DemoBudgetError']):
        draft_authorization(restarted)
    assert gate.ledger.read_bytes() == before


@pytest.mark.parametrize('phase', [0, 1, 2])
@pytest.mark.parametrize('failure', ['incomplete', 'schema', 'transport', 'http'])
def test_draft_trial_failure_never_repeats_or_proceeds(tmp_path, phase, failure):
    gate = closed_legacy_trial(tmp_path)
    draft_authorization(gate)
    schemas = L['trial_schemas']('draft-v1')
    for schema in schemas[:phase]:
        send(gate, schema)
    count = gate.calls
    def transport(*_args, **_kwargs):
        if failure == 'transport':
            raise TimeoutError('Private synthetic detail')
        return provider_response(status='incomplete' if failure == 'incomplete' else 'completed',
                                 http_status=500 if failure == 'http' else 200)
    def generate(*_args):
        gate.send(transport, None, trial_request(schemas[phase]))
        if failure == 'schema':
            raise ValueError('Private synthetic invalid output')
    with pytest.raises((L['DemoBudgetError'], ValueError)):
        gate.observe_preparation(generate, None, 'prepare', {}, object)
    assert gate.calls == count + 1
    state = L['read_ledger'](gate.ledger.read_bytes())
    assert state['trial']['closed'] and state['halted']
    with pytest.raises(L['DemoBudgetError']):
        send(gate, schemas[phase])
    assert gate.calls == count + 1
    assert 'Private' not in gate.ledger.read_text()


@pytest.mark.parametrize('diagnostic', [False, True])
@pytest.mark.parametrize('tamper', ['source', 'code', 'stop', 'ledger'])
def test_source_code_stop_and_history_are_bound_for_new_permissions(tmp_path, monkeypatch, diagnostic, tamper):
    gate = closed_legacy_trial(tmp_path)
    draft_authorization(gate, diagnostic=diagnostic)
    count = gate.calls
    statement = dict(STATEMENT)
    if tamper == 'source':
        statement['statement'] = 'Changed source'
    if tamper == 'code':
        monkeypatch.setitem(gate.send.__globals__, 'runtime_code_fingerprint', lambda: 'f' * 64)
    if tamper == 'stop':
        (tmp_path / 'STOP').touch()
    if tamper == 'ledger':
        gate.ledger.write_bytes(gate.ledger.read_bytes() + b'{invalid\n')
    with pytest.raises(L['DemoBudgetError']):
        send(gate, 'PreparationDraft', statement=statement)
    assert gate.calls == count


@pytest.mark.parametrize('diagnostic', [False, True])
@pytest.mark.parametrize('bad', ['hash', 'stop', 'budget', 'binding'])
def test_new_authorization_rejections_do_not_append(tmp_path, diagnostic, bad):
    gate = closed_legacy_trial(tmp_path)
    original = gate.ledger.read_bytes()
    options = {}
    if bad == 'hash':
        options['expected_ledger_sha256'] = '0' * 64
    if bad == 'stop':
        (tmp_path / 'STOP').touch()
    if bad == 'budget':
        gate.cap_usd = gate.reserved + Decimal('0.27' if diagnostic else '0.83')
    if bad == 'binding':
        options['problem_id'] = 'not-a-problem'
    with pytest.raises(L['DemoBudgetError']):
        draft_authorization(gate, diagnostic=diagnostic, **options)
    assert gate.ledger.read_bytes() == original


@pytest.mark.parametrize('reason', ['provider_refusal', 'manual_stop', 'rubric_trial_complete', 'unknown'])
def test_draft_trial_is_not_a_general_recovery_switch(tmp_path, reason):
    gate = closed_legacy_trial(tmp_path)
    gate.record(kind='halted', call=gate.calls, error_type='DemoBudgetError', failure_kind=reason)
    before = gate.ledger.read_bytes()
    with pytest.raises(L['DemoBudgetError']):
        draft_authorization(gate)
    assert gate.ledger.read_bytes() == before


def test_single_draft_diagnostic_after_closed_trial_does_not_revive_trial(tmp_path):
    gate = closed_legacy_trial(tmp_path / 'budget-control')
    before, count, reserve = gate.ledger.read_bytes(), gate.calls, gate.reserved
    draft_authorization(gate, diagnostic=True)
    send(gate, 'PreparationDraft')
    state = L['read_ledger'](gate.ledger.read_bytes())
    assert gate.calls == count + 1 and gate.reserved == reserve + Decimal('.28')
    assert gate.ledger.read_bytes().startswith(before)
    assert state['trial']['closed'] and state['halted'] and gate.halted
    assert state['records'][-1]['kind'] == 'diagnostic_validated'
    assert state['records'][-1]['schema_name'] == 'PreparationDraft'
    frozen = gate.ledger.read_bytes()
    for schema in ('PreparationDraft', 'SuggestedRubric', 'SemanticReview'):
        with pytest.raises(L['DemoBudgetError']):
            send(gate, schema)
    assert gate.ledger.read_bytes() == frozen
    report = diagnostic_report(tmp_path)
    assert report['ultimo_diagnostico'] == dict(schema='PreparationDraft', contrato='draft-v1',
                                              consumido=True, reinicio_nao_renova_permissao=True)
    assert report['ensaio_rubrica']['schemas'][0] == 'PreparationProposal'
    assert report['ensaio_rubrica']['encerrado']
    assert report['ultima_resposta']['schema_name'] == 'PreparationDraft'


def test_diagnostic_reports_selected_trial_without_global_schema_rewrite(tmp_path):
    gate = closed_legacy_trial(tmp_path / 'budget-control')
    draft_authorization(gate)
    send(gate, 'PreparationDraft')
    before = gate.ledger.read_bytes()
    report = diagnostic_report(tmp_path)
    assert report['ensaio_rubrica']['schemas'] == list(L['trial_schemas']('draft-v1'))
    assert report['ensaio_rubrica']['contrato'] == 'draft-v1'
    assert report['ensaio_rubrica']['chamadas_consumidas'] == 1
    assert report['interrompido'] and not report['pode_chamada_preparacao']
    assert gate.ledger.read_bytes() == before


def test_unconsumed_draft_diagnostic_dies_on_restart(tmp_path):
    gate = closed_legacy_trial(tmp_path)
    draft_authorization(gate, diagnostic=True)
    before = gate.ledger.read_bytes()
    other = L['LiveBudget'](tmp_path)
    with pytest.raises(L['DemoBudgetError']):
        send(other, 'PreparationDraft')
    with pytest.raises(L['DemoBudgetError']):
        draft_authorization(other, diagnostic=True)
    assert gate.ledger.read_bytes() == before


def test_replay_rejects_draft_disguised_as_legacy_event(tmp_path):
    gate = closed_legacy_trial(tmp_path)
    draft_authorization(gate)
    rows = [json.loads(line) for line in gate.ledger.read_bytes().splitlines()]
    # The last event was newly authorized. Removing its explicit contract cannot
    # reinterpret historical schemas or turn this into a valid legacy grant.
    del rows[-1]['preparation_contract']
    with pytest.raises(L['DemoBudgetError']):
        L['read_ledger'](('\n'.join(json.dumps(r) for r in rows) + '\n').encode())


def test_draft_diagnostic_validation_without_matching_call_is_rejected(tmp_path):
    gate = closed_legacy_trial(tmp_path)
    before = gate.ledger.read_bytes()
    fake = dict(kind='diagnostic_validated', call=gate.calls,
                schema_name='PreparationDraft', diagnostic_authorization_id='a' * 64)
    with pytest.raises(L['DemoBudgetError']):
        L['read_ledger'](before + (json.dumps(fake) + '\n').encode())


@pytest.mark.parametrize('args', [
    ['--preparation-contract', 'draft-v1'],
    ['--serve', '--preparation-contract', 'draft-v1'],
    ['--serve', '--preparation-contract', 'draft-v1', '--authorize-dynamic-run'],
    ['--serve', '--preparation-contract', 'draft-v1', '--authorize-preparation-diagnostic',
     '--expected-ledger-sha256', 'a' * 64, '--expected-halt-sha256', 'b' * 64],
])
def test_incomplete_draft_cli_fails_before_environment_or_credentials(monkeypatch, args):
    monkeypatch.setattr(sys, 'argv', ['launcher', *args])
    monkeypatch.setitem(L['main'].__globals__, 'configure',
                        lambda: pytest.fail('No environment/credential access allowed'))
    with pytest.raises(SystemExit) as result:
        L['main']()
    assert result.value.code == 2


def test_real_provider_adapter_under_gate_validates_draft_without_followup(tmp_path, monkeypatch):
    import httpx
    import openai
    from test_dynamic_preparation_provider_draft import draft_data
    from confia_lean_auditor.dynamic.preparation_models import PreparationProposal
    from confia_lean_auditor.dynamic.provider import OpenAIPreparationProvider
    from confia_lean_auditor.dynamic.preparation import PreparationService, TEACHER_CONTRACT_ENV
    gate = closed_legacy_trial(tmp_path)
    draft_authorization(gate, diagnostic=True)
    calls = []
    raw = json.dumps(draft_data(), ensure_ascii=False)
    class Client:
        def __init__(self, **options):
            assert options['max_retries'] == 0
            self.responses = self
        def __enter__(self): return self
        def __exit__(self, *_args): pass
        def create(self, **request):
            calls.append(request['text']['format']['name'])
            gate.send(lambda *_a, **_k: provider_response(status='completed'), None,
                      httpx.Request('POST', 'https://api.openai.com/v1/responses', json=request))
            return SimpleNamespace(status='completed', output_text=raw,
                                   model='gpt-4.1', id='resp-draft-test')
    monkeypatch.setattr(openai, 'OpenAI', Client)
    monkeypatch.setenv('OPENAI_API_KEY', 'synthetic-test-only')
    monkeypatch.setenv('CONFIA_DYNAMIC_LLM_ENABLED', '1')
    monkeypatch.delenv('CONFIA_DYNAMIC_REASONING_EFFORT', raising=False)
    monkeypatch.setenv('CONFIA_DYNAMIC_MODEL', 'gpt-4.1')
    monkeypatch.setenv(TEACHER_CONTRACT_ENV, 'draft-v1')
    service = PreparationService(object())
    result, provenance = gate.observe_preparation(OpenAIPreparationProvider.generate,
        service.provider, 'prepare', {'statement': STATEMENT}, PreparationProposal)
    assert isinstance(result, PreparationProposal)
    assert calls == ['PreparationDraft']
    assert provenance.raw_output == raw
    assert 'dynamic-preparation-draft.v1' in provenance.schema_version
    assert L['read_ledger'](gate.ledger.read_bytes())['records'][-1]['kind'] == 'diagnostic_validated'
    assert gate.halted and raw not in gate.ledger.read_text()
