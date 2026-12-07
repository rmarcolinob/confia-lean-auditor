"""Purely synthetic ledger replay; never contacts the provider."""
import hashlib
import importlib.util
import json
from pathlib import Path
import tempfile
import pytest
import httpx

SCRIPT = Path(__file__).resolve().parents[1] / 'scripts' / 'run_teacher_direct_live.py'
spec = importlib.util.spec_from_file_location('confia_live_test', SCRIPT)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)


def synthetic_gate(tmp_path):
    path = tmp_path / 'budget-control'
    gate = mod.LiveBudget(path)
    gate.record(kind='budget_extension', cap_usd='25.00', max_calls=100)
    gate.record(kind='dynamic_budget_extension', cap_usd='35.00', max_calls=140,
                previous_cap_usd='25.00')
    gate.record(kind='reserved', call=1, group='preparation', model=mod.MODEL_PREPARATION,
                schema_name='PreparationProposal', reserved_usd='0.28', max_output_tokens=10000,
                cumulative_reserved_usd='0.28')
    gate.record(kind='response',call=1,status='completed',http_status=200,
                group='preparation', schema_name='PreparationProposal',model=mod.MODEL_PREPARATION)
    gate.record(kind='halted',call=1,error_type='ProviderFailure',failure_kind='content_validation_error')
    state=gate._state()
    ident='a'*64
    gate.record(kind='semantic_trial_authorized',authorization_id=ident,
                expected_ledger_sha256=state['ledger_sha256'],halt_sha256=state['halt_sha256'],
                schema_name='rubric_decision',model=mod.MODEL_SEMANTIC,
                problem_id='TME2026P5',item_id='a',max_requests=1,
                max_output_tokens=4000,reserved_usd='0.29',code_content_sha256='b'*64)
    gate.record(kind='reserved',call=2,group='semantic',model=mod.MODEL_SEMANTIC,
                schema_name='rubric_decision',max_output_tokens=4000,reserved_usd='0.29',
                cumulative_reserved_usd='0.57',semantic_trial_authorization_id=ident,
                source_sha256='c'*64,statement_sha256='d'*64)
    gate.record(kind='response',call=2,group='semantic',model=mod.MODEL_SEMANTIC,
                schema_name='rubric_decision',status='completed',http_status=200)
    gate.record(kind='semantic_trial_validated',call=2,schema_name='rubric_decision',
                semantic_trial_authorization_id=ident)
    gate.record(kind='halted',call=2,error_type='DemoBudgetError',
                failure_kind='semantic_trial_complete',semantic_trial_authorization_id=ident)
    state=gate._state()
    assert state['halted'] is True
    assert state['semantic_trial']['closed'] is True
    assert state['reserved']==mod.Decimal('0.57')
    return gate,state


def authorize(gate,state):
    return mod.LiveBudget(gate.folder,authorize_operational=True,
             expected_ledger_sha256=state['ledger_sha256'],
             expected_halt_sha256=state['halt_sha256'])


def test_live_transition_and_restart(tmp_path):
    gate,state=synthetic_gate(tmp_path)
    operational=authorize(gate,state)
    assert not operational.halted
    assert operational.operational
    assert operational.cap_usd == mod.Decimal('100.00')
    assert operational.max_calls == 400
    assert mod.LiveBudget(gate.folder).operational
    assert not mod.LiveBudget(gate.folder).halted
    new_state=operational._state()
    assert new_state['calls']==2 and new_state['reserved'] == mod.Decimal('0.57')
    assert [x['kind'] for x in new_state['records']].count('operational_authorized') == 1
    for offset in (3,4):
        body={'model':'gpt-6.1-sol','store':False,'max_output_tokens':4000,
              'input':[{'role':'system','content':'test'}, {'role':'user','content':'{}'}],
              'reasoning':{'effort':'medium'},
              'text':{'format':{'name':'rubric_decision','type':'json_schema','schema':{'type':'object'}}}}
        request=httpx.Request('POST','https://api.openai.com/v1/responses', json=body)
        def fake_original(client, req, **kwargs):
            return httpx.Response(200,request=req,json={'status':'completed','model':'gpt-6.1-sol',
              'id':'resp_abc', 'usage':{'input_tokens':10,'output_tokens':10,'total_tokens':20}})
        resp=operational.send(fake_original, object(),request)
        assert resp.status_code==200
        refreshed=mod.LiveBudget(gate.folder)
        assert not refreshed.halted
        assert refreshed.operational
        assert refreshed.calls == offset
        operational=refreshed
    assert operational._state()['reserved'] == mod.Decimal('1.15')


def test_replay_rejects_unauthorized_and_hash_tamper(tmp_path):
    gate,state=synthetic_gate(tmp_path)
    for bad in ['x'*64,'']:
        with pytest.raises(mod.DemoBudgetError):
            mod.LiveBudget(gate.folder,authorize_operational=True,
                expected_ledger_sha256=bad,expected_halt_sha256=state['halt_sha256'])
    assert gate._state()['ledger_sha256']==state['ledger_sha256']
    operational=authorize(gate,state)
    with pytest.raises(mod.DemoBudgetError):
        authorize(operational,state)
    assert operational._state()['cap_usd'] == mod.Decimal('100.00')
    data=gate.ledger.read_bytes()
    damaged=data.replace(b'"cap_usd": "100.00"',b'"cap_usd": "101.00"')
    assert damaged != data
    with pytest.raises(mod.DemoBudgetError):
        mod.read_ledger(damaged)


def test_new_plan_and_old_halt_not_authorized(tmp_path):
    empty=mod.LiveBudget(tmp_path/'empty')
    with pytest.raises(mod.DemoBudgetError):
        mod.LiveBudget(empty.folder,authorize_operational=True,
          expected_ledger_sha256=empty.ledger_sha256,expected_halt_sha256='a'*64)
    assert mod.LiveBudget(empty.folder).cap_usd==mod.Decimal('10.00')


def test_stop_blocks_live_even_after_authorization(tmp_path):
    gate,state=synthetic_gate(tmp_path)
    op=authorize(gate,state)
    (gate.folder/'STOP').write_text('')
    request=httpx.Request('POST','https://api.openai.com/v1/responses', json={})
    with pytest.raises(mod.DemoBudgetError):
        op.send(lambda *a,**k: None,object(),request)
    assert op._state()['halted']


def test_invalid_request_never_sent(tmp_path):
    gate,state=synthetic_gate(tmp_path)
    op=authorize(gate,state)
    request=httpx.Request('POST','https://api.openai.com/v1/other', json={})
    sent=[]
    with pytest.raises(mod.DemoBudgetError):
        op.send(lambda *a,**k: sent.append(1),object(),request)
    assert not sent
    assert op._state()['halted']


def test_rate_budget_not_unbounded(tmp_path):
    gate,state=synthetic_gate(tmp_path)
    op=authorize(gate,state)
    assert op.max_calls==400
    assert op.cap_usd==mod.Decimal('100.00')
    assert op.reserved==mod.Decimal('0.57')
    # Already-reserved historical USD 0.57 stays included in the 100-dollar cap.


def test_historical_120_calls_34_76_transition(tmp_path):
    gate = mod.LiveBudget(tmp_path/'history120')
    gate.record(kind='budget_extension', cap_usd='25.00', max_calls=100)
    gate.record(kind='dynamic_budget_extension', cap_usd='35.00', max_calls=140,
                previous_cap_usd='25.00')
    amount = mod.Decimal('0')
    # 113 semantic + 4 preparation (last four are preparation, final one failed validation).
    for i in range(1, 118):
        is_semantic = i <= 113
        reserve = mod.Decimal('0.29' if is_semantic else '0.28')
        amount += reserve
        group = 'semantic' if is_semantic else 'preparation'
        schema = 'rubric_decision' if is_semantic else 'PreparationProposal'
        model = mod.MODEL_SEMANTIC if is_semantic else mod.MODEL_PREPARATION
        gate.record(kind='reserved',call=i,group=group,model=model,
           schema_name=schema,max_output_tokens=4000 if is_semantic else 10000,
           reserved_usd=str(reserve),cumulative_reserved_usd=str(amount))
        gate.record(kind='response',call=i,status='completed',http_status=200,
           group=group, model=model, schema_name=schema)
    assert amount == mod.Decimal('33.89')
    gate.record(kind='halted',call=117,failure_kind='content_validation_error',error_type='ProviderFailure')
    st=gate._state()
    ident='f'*64
    gate.record(kind='semantic_trial_authorized',authorization_id=ident,
       expected_ledger_sha256=st['ledger_sha256'],halt_sha256=st['halt_sha256'],
       schema_name='rubric_decision',model=mod.MODEL_SEMANTIC,
       problem_id='TME2026P5',item_id='a',max_requests=3,max_output_tokens=4000,
       reserved_usd='0.29', code_content_sha256='e'*64)
    for i in range(118,121):
        amount+=mod.Decimal('0.29')
        gate.record(kind='reserved',call=i,group='semantic',model=mod.MODEL_SEMANTIC,
            schema_name='rubric_decision',max_output_tokens=4000,reserved_usd='0.29',
            cumulative_reserved_usd=str(amount),semantic_trial_authorization_id=ident,
            source_sha256='c'*64,statement_sha256='d'*64)
        gate.record(kind='response',call=i,status='completed',http_status=200,
            schema_name='rubric_decision',model=mod.MODEL_SEMANTIC,group='semantic')
        gate.record(kind='semantic_trial_validated',call=i,schema_name='rubric_decision',
            semantic_trial_authorization_id=ident)
    gate.record(kind='halted',call=120,error_type='DemoBudgetError',
        failure_kind='semantic_trial_complete', semantic_trial_authorization_id=ident)
    st=gate._state()
    assert st['calls'] == 120
    assert st['reserved'] == mod.Decimal('34.76')
    assert st['halted']
    activated=authorize(gate,st)
    st2=activated._state()
    assert st2['calls'] == 120
    assert st2['reserved'] == mod.Decimal('34.76')
    assert st2['cap_usd'] == mod.Decimal('100.00')
    assert st2['max_calls'] == 400
    assert not st2['halted'] and st2['operational']
