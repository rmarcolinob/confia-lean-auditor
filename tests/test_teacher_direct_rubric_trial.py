"""No network: sequential, one-shot rubric trial over append-only LIVE history."""
import json
from decimal import Decimal
from pathlib import Path
import runpy
import pytest
from test_teacher_direct_live_launcher import (L, interrupted_gate, authorize,
    preparation_request, provider_response)
from confia_lean_auditor.submissions.integrity import canonical_sha256

PID='dyn_'+'a'*32
STATEMENT=dict(problem_id=PID,statement='Synthetic equation',max_score='10')


def diagnostic_completed(tmp_path):
    gate=interrupted_gate(tmp_path)
    authorize(gate)
    def generate(*_):
        gate.send(lambda *_a,**_k: provider_response(status='completed'),None,preparation_request())
        return ('validated-test-value',None)
    gate.observe_preparation(generate,None,'prepare',{},object)
    return gate


def authorize_trial(gate,**updates):
    state=L['read_ledger'](gate.ledger.read_bytes())
    args=dict(expected_ledger_sha256=state['ledger_sha256'],expected_halt_sha256=state['halt_sha256'],
        problem_id=PID,statement_payload_sha256=canonical_sha256(STATEMENT))
    args.update(updates)
    gate.authorize_rubric_trial(**args)


def trial_request(schema,statement=STATEMENT):
    req=preparation_request(schema);body=json.loads(req.body)
    body['input'][1]['content']=json.dumps(dict(statement=statement))
    req.body=json.dumps(body).encode();return req


def send(gate,schema,status='completed',fail_validation=False,statement=STATEMENT):
    def generate(*_):
        gate.send(lambda *_a,**_k: provider_response(status=status),None,trial_request(schema,statement))
        if fail_validation:raise ValueError('synthetic invalid schema')
        return ('validated-test-value',None)
    return gate.observe_preparation(generate,None,'test',{},object)


def test_three_ordered_calls_then_fourth_blocked_no_refund(tmp_path):
    gate=diagnostic_completed(tmp_path);before=gate.ledger.read_bytes();calls=gate.calls;reserve=gate.reserved
    authorize_trial(gate)
    for schema in L['RUBRIC_TRIAL_SCHEMAS']:send(gate,schema)
    assert gate.calls==calls+3 and gate.reserved==reserve+Decimal('.84')
    assert gate.ledger.read_bytes().startswith(before)
    state=L['read_ledger'](gate.ledger.read_bytes())
    assert state['trial']['closed'] and state['trial']['next']==3 and state['halted']
    assert state['halt']['failure_kind']=='rubric_trial_complete'
    frozen=gate.ledger.read_bytes()
    with pytest.raises(L['DemoBudgetError']):send(gate,'PreparationProposal')
    assert gate.ledger.read_bytes()==frozen
    recovered=L['LiveBudget'](tmp_path)
    assert recovered.calls==gate.calls and recovered.reserved==gate.reserved
    with pytest.raises(L['DemoBudgetError']):send(recovered,'PreparationProposal')
    with pytest.raises(L['DemoBudgetError']):authorize_trial(recovered)


@pytest.mark.parametrize('schema',['SuggestedRubric','SemanticReview','rubric_decision','dynamic_credit_decision'])
def test_wrong_first_schema_aborts_without_transport_or_reserve(tmp_path,schema):
    gate=diagnostic_completed(tmp_path);authorize_trial(gate);calls=gate.calls
    with pytest.raises(L['DemoBudgetError']):send(gate,schema)
    assert gate.calls==calls and L['read_ledger'](gate.ledger.read_bytes())['trial']['closed']
    with pytest.raises(L['DemoBudgetError']):send(gate,'PreparationProposal')


@pytest.mark.parametrize('completed',[0,1,2])
def test_restart_never_restores_remaining_permission_or_reauthorizes(tmp_path,completed):
    gate=diagnostic_completed(tmp_path);authorize_trial(gate)
    for schema in L['RUBRIC_TRIAL_SCHEMAS'][:completed]:send(gate,schema)
    frozen=gate.ledger.read_bytes();recovered=L['LiveBudget'](tmp_path)
    with pytest.raises(L['DemoBudgetError']):send(recovered,L['RUBRIC_TRIAL_SCHEMAS'][completed])
    with pytest.raises(L['DemoBudgetError']):authorize_trial(recovered)
    assert gate.ledger.read_bytes()==frozen


@pytest.mark.parametrize('position',[0,1,2])
@pytest.mark.parametrize('failure',['incomplete','schema','transport','http'])
def test_failure_consumes_call_and_blocks_followup(tmp_path,position,failure):
    gate=diagnostic_completed(tmp_path);authorize_trial(gate)
    for schema in L['RUBRIC_TRIAL_SCHEMAS'][:position]:send(gate,schema)
    before=gate.calls;schema=L['RUBRIC_TRIAL_SCHEMAS'][position]
    def transport(*_a,**_k):
        if failure=='transport':raise TimeoutError()
        return provider_response(status='incomplete' if failure=='incomplete' else 'completed',http_status=500 if failure=='http' else 200)
    def generate(*_):
        gate.send(transport,None,trial_request(schema))
        if failure=='schema':raise ValueError('invalid schema')
    with pytest.raises((L['DemoBudgetError'],ValueError)):gate.observe_preparation(generate,None,'test',{},object)
    assert gate.calls==before+1
    state=L['read_ledger'](gate.ledger.read_bytes());assert state['trial']['closed']
    with pytest.raises(L['DemoBudgetError']):send(gate,schema)
    assert gate.calls==before+1


def test_requires_validation_before_next_schema(tmp_path):
    gate=diagnostic_completed(tmp_path);authorize_trial(gate)
    gate.send(lambda *_a,**_k:provider_response(status='completed'),None,trial_request('PreparationProposal'))
    with pytest.raises(L['DemoBudgetError']):send(gate,'SuggestedRubric')


@pytest.mark.parametrize('tamper',['stop','source','code','history'])
def test_stop_and_binding_changes_fail_closed(tmp_path,monkeypatch,tamper):
    gate=diagnostic_completed(tmp_path);authorize_trial(gate);before=gate.calls
    if tamper=='stop':(tmp_path/'STOP').touch()
    if tamper=='code':monkeypatch.setitem(gate.send.__globals__,'runtime_code_fingerprint',lambda:'f'*64)
    if tamper=='history':gate.ledger.write_bytes(gate.ledger.read_bytes()+b'invalid\n')
    with pytest.raises(L['DemoBudgetError']):send(gate,'PreparationProposal',statement=dict(STATEMENT,statement='changed') if tamper=='source' else STATEMENT)
    assert gate.calls==before


def test_authorization_cas_stop_and_full_sequence_budget(tmp_path):
    gate=diagnostic_completed(tmp_path);frozen=gate.ledger.read_bytes()
    with pytest.raises(L['DemoBudgetError']):authorize_trial(gate,expected_ledger_sha256='0'*64)
    (tmp_path/'STOP').touch()
    with pytest.raises(L['DemoBudgetError']):authorize_trial(gate)
    (tmp_path/'STOP').unlink()
    gate.max_calls=gate.calls+2
    with pytest.raises(L['DemoBudgetError']):authorize_trial(gate)
    gate.max_calls=40;gate.cap_usd=gate.reserved+Decimal('.83')
    with pytest.raises(L['DemoBudgetError']):authorize_trial(gate)
    assert gate.ledger.read_bytes()==frozen


def test_operator_can_close_after_preparation_without_other_calls(tmp_path):
    gate=diagnostic_completed(tmp_path);authorize_trial(gate);send(gate,'PreparationProposal');before=gate.calls
    state=L['read_ledger'](gate.ledger.read_bytes())
    recovered=L['LiveBudget'](tmp_path)
    recovered.close_rubric_trial(expected_ledger_sha256=state['ledger_sha256'],expected_halt_sha256=state['halt_sha256'])
    with pytest.raises(L['DemoBudgetError']):send(gate,'SuggestedRubric')
    assert gate.calls==before and L['read_ledger'](gate.ledger.read_bytes())['trial']['closed']


def test_history_cannot_authorize_out_of_order_or_four_calls(tmp_path):
    gate=diagnostic_completed(tmp_path);authorize_trial(gate);send(gate,'PreparationProposal')
    rows=[json.loads(line) for line in gate.ledger.read_bytes().splitlines()]
    last=next(r for r in reversed(rows) if r['kind']=='reserved')
    last['schema_name']='SemanticReview'
    with pytest.raises(L['DemoBudgetError']):L['read_ledger'](('\n'.join(json.dumps(r) for r in rows)+'\n').encode())


def test_diagnostic_reports_consumed_sequence_without_restoring_permission(tmp_path):
    gate=diagnostic_completed(tmp_path/'budget-control');authorize_trial(gate);send(gate,'PreparationProposal')
    diagnose=runpy.run_path(str(Path(__file__).parents[1]/'scripts/diagnose_dynamic_live.py'))
    report=diagnose['budget_report'](tmp_path)
    assert report['ensaio_rubrica']['chamadas_consumidas']==1
    assert report['ensaio_rubrica']['reinicio_nao_renova_permissao']
    assert report['interrompido'] and not report['pode_chamada_semantica']


def test_concurrent_rejection_cannot_append_validation_to_closed_trial(tmp_path):
    gate=diagnostic_completed(tmp_path);authorize_trial(gate)
    def generate(*_):
        gate.send(lambda *_a,**_k:provider_response(status='completed'),None,trial_request('PreparationProposal'))
        with pytest.raises(L['DemoBudgetError']):
            gate.send(lambda *_a,**_k:pytest.fail('No extra transport'),None,trial_request('PreparationProposal'))
        return ('validated-test-value',None)
    with pytest.raises(L['DemoBudgetError']):gate.observe_preparation(generate,None,'test',{},object)
    assert L['read_ledger'](gate.ledger.read_bytes())['trial']['closed']


def test_real_provider_validation_and_services_three_schemas_offline(tmp_path,monkeypatch):
    from types import SimpleNamespace
    import openai
    from test_dynamic_dy2 import proposal,suggestion
    from test_dynamic_dy1 import ACTOR
    from confia_lean_auditor.dynamic.models import CreateProblem,PreparationRequest,SuggestionRequest
    from confia_lean_auditor.dynamic.store import DynamicStore
    from confia_lean_auditor.dynamic.preparation import PreparationService
    from confia_lean_auditor.dynamic.provider import OpenAIPreparationProvider
    store=DynamicStore(tmp_path/'dynamic')
    doc=store.create(CreateProblem(statement='Resolva em R: x²-5x+6=0.',max_score='10',correction_mode='DYNAMIC'),ACTOR)
    pid=doc['problem']['problem_id'];statement=store._load(pid)[0].statements[-1].model_dump(mode='json')
    gate=diagnostic_completed(tmp_path/'budget-control')
    authorize_trial(gate,problem_id=pid,statement_payload_sha256=canonical_sha256(statement))
    values=dict(PreparationProposal=proposal(),SuggestedRubric=suggestion(),SemanticReview=dict(warnings=[],
        overlap_detected=False,vague_criteria=False,impossible_dependency=False,absent_information_required=False,
        unjustified_single_strategy=False,rationale='Synthetic review, not real validation.'))
    calls=[]
    class Client:
        def __init__(self,**kwargs):
            assert kwargs['max_retries']==0
            self.responses=self
        def __enter__(self):return self
        def __exit__(self,*args):pass
        def create(self,**request):
            import httpx
            schema=request['text']['format']['name'];calls.append(schema)
            r=gate.send(lambda *_a,**_k:provider_response(status='completed'),None,
                httpx.Request('POST','https://api.openai.com/v1/responses',json=request))
            return SimpleNamespace(status='completed',model='gpt-4.1',id='resp-test',output_text=json.dumps(values[schema]))
    monkeypatch.setattr(openai,'OpenAI',Client)
    monkeypatch.setenv('OPENAI_API_KEY','synthetic-test-only');monkeypatch.setenv('CONFIA_DYNAMIC_LLM_ENABLED','1')
    generate=OpenAIPreparationProvider.generate
    monkeypatch.setattr(OpenAIPreparationProvider,'generate',lambda provider,op,payload,typ:gate.observe_preparation(generate,provider,op,payload,typ))
    service=PreparationService(store)
    doc=service.start(pid,PreparationRequest(expected_revision=doc['revision']),ACTOR)
    assert doc['current_preparation']['status']=='READY_FOR_REVIEW'
    assert not doc['rubrics']
    doc=service.suggest(pid,SuggestionRequest(expected_revision=doc['revision'],preparation_id=doc['current_preparation']['preparation_id']),ACTOR)
    assert calls==list(L['RUBRIC_TRIAL_SCHEMAS'])
    assert doc['rubrics'][-1]['status']=='DRAFT_AI' and not doc['approvals']
    assert L['read_ledger'](gate.ledger.read_bytes())['trial']['closed']


def test_fingerprint_is_independent_of_launcher_path_spelling(monkeypatch):
    root=Path(__file__).parents[1]
    monkeypatch.chdir(root)
    relative=runpy.run_path('scripts/run_teacher_direct_live.py')
    assert relative['runtime_code_fingerprint']()==L['runtime_code_fingerprint']()


@pytest.mark.parametrize('args',[
    ['--authorize-rubric-trial'],
    ['--serve','--authorize-rubric-trial'],
    ['--serve','--trial-problem-id',PID],
    ['--serve','--authorize-rubric-trial','--authorize-preparation-diagnostic'],
    ['--serve','--authorize-rubric-trial','--authorize-dynamic-run'],
])
def test_trial_cli_rejects_incomplete_or_mixed_permissions_before_configuration(monkeypatch,args):
    import sys
    monkeypatch.setattr(sys,'argv',['launcher']+args)
    monkeypatch.setitem(L['main'].__globals__,'configure',lambda:pytest.fail('must reject before credentials'))
    with pytest.raises(SystemExit) as error:L['main']()
    assert error.value.code==2


def test_failed_schema_is_closed_not_waiting_for_resume(tmp_path):
    gate=diagnostic_completed(tmp_path/'budget-control');authorize_trial(gate)
    with pytest.raises(ValueError):send(gate,'PreparationProposal',fail_validation=True)
    diagnose=runpy.run_path(str(Path(__file__).parents[1]/'scripts/diagnose_dynamic_live.py'))
    report=diagnose['budget_report'](tmp_path)
    assert report['ensaio_rubrica']['encerrado']
    assert not report['ensaio_rubrica']['aguardando_validacao']
    assert report['ensaio_rubrica']['chamadas_consumidas']==1
    assert report['gatilho_interrupcao']=='content_validation_error'
