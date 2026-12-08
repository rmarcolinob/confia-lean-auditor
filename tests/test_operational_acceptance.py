"""Authenticated backend acceptance: real engines/SDK/storage, simulated transport.

No mathematical verdicts are patched into the engines. The only simulated
component is the remote Responses endpoint. Every external socket is forbidden.
"""
import json
import socket
from decimal import Decimal
from types import SimpleNamespace

import httpx
import openai
import pytest

from test_core_auth import auth_case
from test_teacher_direct import direct, post, receive, audit
from test_tme_accepted_integration import solution_for, FULL
from test_teacher_operational_live import synthetic_gate, authorize, mod
from test_dynamic_dy2 import proposal
from confia_lean_auditor.dynamic.provider import OpenAIPreparationProvider
from confia_lean_auditor.semantic_policy.service import SemanticProvider
from confia_lean_auditor.dynamic.semantic_credit import DynamicCreditProvider
from confia_lean_auditor.dynamic.models import SuggestedRubric
from confia_lean_auditor.dynamic.preparation_models import PreparationProposal, SemanticReview


STATEMENT = 'Resolva nos reais x² - 7x + 12 = 0, justificando o método e as raízes.'
SOLUTIONS = {
    'correct': 'Fatoro como (x-3)(x-4). Pelo produto nulo obtenho três e quatro.',
    'partial': 'Fatoro como (x-3)(x-4). Pelo produto nulo falta concluir as raízes.',
    'wrong': 'Divido o termo independente por sete e concluo que a única raiz é doze sétimos.',
    'failure': 'Divido o termo independente por sete e concluo que a única raiz é doze sétimos.',
}


def preparation():
    # A distinct statement; real exact checkers verify the changed coefficients.
    raw = json.dumps(proposal(), ensure_ascii=False)
    for before, after in [('x² - 5x + 6', 'x² - 7x + 12'),
                          ('x^2-5*x+6', 'x^2-7*x+12'), ('(x-2)(x-3)', '(x-3)(x-4)'),
                          ('(x-2)*(x-3)', '(x-3)*(x-4)'), ('2 e 3', '3 e 4'),
                          ('{2,3}', '{3,4}'), ('["2", "3"]', '["3", "4"]')]:
        raw = raw.replace(before, after)
    return json.loads(raw)


def rubric():
    return dict(max_score='10', warnings=[], criteria=[
        dict(criterion_id='method', title='Método', description='Justificar a fatoração equivalente.',
             max_points='4', order=1, dependencies=[], dependency_rules=[], credit_levels=[],
             notes='', teacher_guidance='', evidence=None),
        dict(criterion_id='roots', title='Raízes', description='Aplicar produto nulo e concluir ambas as raízes.',
             max_points='6', order=2, dependencies=[], dependency_rules=[],
             credit_levels=[dict(level_id='initial', points='2', description='Identifica o produto nulo, sem concluir as raízes.')],
             notes='', teacher_guidance='', evidence=None),
    ])


@pytest.fixture
def wire(direct, monkeypatch):
    def deny(*a, **kw):
        pytest.fail('External network forbidden in integrated acceptance')
    for name in ('connect', 'connect_ex'):
        monkeypatch.setattr(socket.socket, name, deny)
    monkeypatch.setattr(socket, 'create_connection', deny)
    monkeypatch.setattr(socket, 'getaddrinfo', deny)
    for key, value in {'OPENAI_API_KEY':'offline-only', 'CONFIA_DYNAMIC_LLM_ENABLED':'1',
                       'CONFIA_SEMANTIC_LLM_ENABLED':'1', 'CONFIA_DYNAMIC_MODEL':'gpt-4.1',
                       'CONFIA_SEMANTIC_MODEL':'gpt-6.1-sol', 'CONFIA_SEMANTIC_REASONING_EFFORT':'medium'}.items():
        monkeypatch.setenv(key, value)
    monkeypatch.delenv('CONFIA_DYNAMIC_REASONING_EFFORT', raising=False)
    gate, state = synthetic_gate(direct[2])
    gate = authorize(gate, state)
    wire = SimpleNamespace(gate=gate, calls=[], scenario='correct', fail_schema=None, invalid_schema=None)
    real = openai.OpenAI

    def remote(request):
        body = json.loads(request.content)
        wire.calls.append(body)
        name = body['text']['format']['name']
        payload = json.loads(body['input'][-1]['content'])
        incomplete = name == wire.fail_schema or (wire.scenario == 'failure' and name in {'rubric_decision', 'dynamic_credit_decision'})
        if name == 'PreparationProposal': result = preparation()
        elif name == 'SuggestedRubric': result = rubric()
        elif name == 'SemanticReview':
            result = dict(warnings=[], overlap_detected=False, vague_criteria=False,
                          impossible_dependency=False, absent_information_required=False,
                          unjustified_single_strategy=False, rationale='Método e conclusão são distintos; métodos equivalentes são aceitos.')
        else:
            assert name in {'rubric_decision', 'dynamic_credit_decision'}, name
            cid = payload.get('criterion', {}).get('criterion_id')
            state = 'not_met' if wire.scenario in {'wrong', 'failure'} else 'partial' if wire.scenario == 'partial' and cid == 'roots' else 'met'
            result = dict(decision=state, justification={
                'met':'A fatoração equivalente e o produto nulo sustentam o critério apresentado.',
                'partial':'O produto nulo foi identificado, mas faltou concluir as duas raízes.',
                'not_met':'A operação proposta não sustenta o objetivo matemático do critério.'}[state],
                quotes=[payload['accepted_item_evidence'][0]['source_text'] if payload.get('accepted_item_evidence') else payload['solution']])
            if name == 'dynamic_credit_decision':
                result.update(level_id='initial' if state == 'partial' else None,
                              finding='MATHEMATICAL_ERROR' if state == 'not_met' else 'INCOMPLETE_DEVELOPMENT' if state == 'partial' else 'VALID_ARGUMENT', dependencies=[])
        if name == wire.invalid_schema:
            result = {}  # HTTP completed is not necessarily a valid mathematical response.
        elif name in {'PreparationProposal', 'SuggestedRubric', 'SemanticReview'}:
            # Include even nullable/default fields required by the strict wire schema.
            contract = {'PreparationProposal':PreparationProposal, 'SuggestedRubric':SuggestedRubric,
                        'SemanticReview':SemanticReview}[name]
            result = contract.model_validate(result).model_dump(mode='json')
        return httpx.Response(200, json=dict(id=f'resp_acceptance_{len(wire.calls)}', object='response',
            created_at=1, model=body['model'], status='incomplete' if incomplete else 'completed',
            incomplete_details={'reason':'max_output_tokens'} if incomplete else None,
            usage=dict(input_tokens=100, output_tokens=0 if incomplete else 100, total_tokens=100 if incomplete else 200),
            output=[] if incomplete else [dict(type='message', id='msg_fixture', role='assistant', status='completed',
                content=[dict(type='output_text', text=json.dumps(result, ensure_ascii=False), annotations=[])])]))

    def client(**kw):
        assert kw['max_retries'] == 0
        return real(**kw, http_client=httpx.Client(transport=httpx.MockTransport(remote)))
    monkeypatch.setattr(openai, 'OpenAI', client)
    send = httpx.Client.send
    def guarded(client, request, **kw):
        if request.url.host == 'api.openai.com':
            return gate.send(send, client, request, **kw)
        assert request.url.host == 'testserver', request.url
        return send(client, request, **kw)
    monkeypatch.setattr(httpx.Client, 'send', guarded)
    generate = OpenAIPreparationProvider.generate
    monkeypatch.setattr(OpenAIPreparationProvider, 'generate', lambda self, *a, **kw: gate.observe_preparation(generate, self, *a, **kw))
    semantic = SemanticProvider.__call__
    monkeypatch.setattr(SemanticProvider, '__call__', lambda self, *a, **kw: gate.observe_semantic(semantic, self, *a, **kw))
    credit = DynamicCreditProvider.__call__
    monkeypatch.setattr(DynamicCreditProvider, '__call__', lambda self, *a, **kw: gate.observe_semantic(credit, self, *a, credit=True, **kw))
    return wire


def create_dynamic(client):
    doc = post(client, '/dynamic/problems', dict(statement=STATEMENT, max_score='10', correction_mode='DYNAMIC'), 201)
    base = '/dynamic/problems/' + doc['problem']['problem_id']
    doc = post(client, base + '/preparations', dict(expected_revision=doc['revision']), 201)
    prep = doc['current_preparation']
    assert prep['status'] in {'READY_FOR_REVIEW', 'REVIEW_REQUIRED'}
    assert all(c['status'] == 'VERIFIED_WITHIN_SCOPE' and c['formal_status'] == 'FORMAL_NOT_ATTEMPTED' for c in prep['analysis']['verifier_plan'])
    doc = post(client, base + '/rubric-suggestion', dict(expected_revision=doc['revision'], preparation_id=prep['preparation_id']))
    assert not doc['approvals']
    assert doc['rubrics'][-1]['generation']['generation']['schema_version'] == 'SuggestedRubric.v2'
    doc = post(client, base + '/rubrics/' + doc['rubrics'][-1]['rubric_id'] + '/approve', dict(expected_revision=doc['revision'], acknowledge_warnings=True))
    return doc


@pytest.mark.parametrize('scenario,expected', [('correct', 10), ('partial', 6), ('wrong', 0), ('failure', None)])
def test_dynamic_complete_acceptance(direct, wire, scenario, expected):
    client, factory, root = direct
    doc = create_dynamic(client)
    wire.scenario = scenario
    case = receive(client, doc['problem']['problem_id'], SOLUTIONS[scenario])
    run = audit(client, case)
    base = f"/dynamic/attempts/{case['case_id']}/audits/{run['audit_run_id']}"
    review = post(client, base + '/independent-reviews', dict(execution_key='acceptance'), 201)
    rec = post(client, base + '/reconciliations', dict(independent_review_id=review['review']['review_id']), 201)['reconciliation']
    assert run['result']['score'] == expected, run['result']
    score = rec['reconciled_suggested_score']
    assert (Decimal(score) if score is not None else None) == expected, rec
    decision = None
    if expected is None:
        assert rec['technical_uncertainty']
        assert wire.gate._state()['halted']
        assert len(wire.calls) == 4  # Preparation, rubric, semantic review, one failed grading call.
        assert client.get(f"/tme/cases/{case['case_id']}/decision").json() is None
    else:
        assert sum(Decimal(c['reconciled_points']) for c in rec['criteria']) == expected
        assert all(c['reason'] for c in rec['criteria'])
        assert all(d['explanation'] for d in run['result']['decisions'])
        assert all(d['semantic_trace']['formal_certification'] is False for d in run['result']['decisions'])
        decision = post(client, f"/tme/cases/{case['case_id']}/decision", dict(audit_run_id=run['audit_run_id'],
            reconciliation_id=rec['reconciliation_id'], max_points='10', final_points=str(expected)), 201)
        assert Decimal(decision['suggested_points']) == expected
        assert factory('direct.teacher').get(f"/tme/cases/{case['case_id']}/decision").json() == decision
    calls = len(wire.calls)
    assert post(client, base + '/independent-reviews', dict(execution_key='acceptance'), 201) == review
    assert factory('direct.teacher').get(base + '/reconciliations').json()[0]['reconciliation'] == rec
    assert client.get(f"/dynamic/problems/{doc['problem']['problem_id']}").json()['approvals'] == doc['approvals']
    assert len(wire.calls) == calls
    (root / 'acceptance-evidence.json').write_text(json.dumps(dict(mode='DYNAMIC', scenario=scenario, run=run, review=review, reconciliation=rec, teacher_decision=decision, reloaded=True), ensure_ascii=False, indent=2))


@pytest.mark.parametrize('scenario,expected', [('correct', 20), ('partial', 19), ('wrong', 0), ('failure', None)])
def test_specialized_complete_acceptance(direct, wire, scenario, expected):
    client, factory, root = direct
    wire.scenario = scenario
    parts = solution_for(1, FULL[1] if scenario != 'partial' else ['a_single_arithmetic_error', *FULL[1][1:]])
    text = '\n\n'.join(f'[{key}]\n' + (value if isinstance(value, str) else value.get('text', '')) for key, value in parts.items())
    if scenario in {'wrong', 'failure'}:
        text = '\n\n'.join(f'[{key}]\n43x+54=30, portanto todos os números têm a propriedade pedida.' for key in 'abcd')
    case = receive(client, 'TME2026P1', text)
    run = audit(client, case)
    (root / 'acceptance-evidence.json').write_text(json.dumps(run, ensure_ascii=False, indent=2))
    assert run['result']['score'] == expected, (run['result']['assessment'], wire.gate._state()['records'][-3:])
    decision = None
    if expected is None:
        assert len(wire.calls) == 1 and wire.gate._state()['halted']
        assert client.get(f"/tme/cases/{case['case_id']}/decision").json() is None
    else:
        assert sum(Decimal(str(i['points_awarded'])) for i in run['result']['assessment']['items']) == expected
        assert all(i['reason'] and i['obligations'] for i in run['result']['assessment']['items'])
        decision = post(client, f"/tme/cases/{case['case_id']}/decision", dict(audit_run_id=run['audit_run_id'], max_points='20', final_points=str(expected)), 201)
        assert Decimal(decision['suggested_points']) == expected
        assert factory('direct.teacher').get(f"/tme/cases/{case['case_id']}/decision").json() == decision
    if scenario == 'correct':
        checks = [f['student_check'] for f in run['result']['bridge']['auditor']['facts'] if f.get('student_check')]
        assert checks and all(c['status'] == 'verified' and c['compiled'] for c in checks)
    assert factory('direct.teacher').get(f"/tme/cases/{case['case_id']}/audits").json()[0]['result'] == run['result']
    (root / 'acceptance-evidence.json').write_text(json.dumps(dict(mode='SPECIALIZED', scenario=scenario, run=run, teacher_decision=decision, reloaded=True), ensure_ascii=False, indent=2))


@pytest.mark.parametrize('schema', ['PreparationProposal', 'SuggestedRubric', 'SemanticReview'])
def test_preparation_failures_preserve_history_without_automatic_retry(direct, wire, schema):
    client, factory, _ = direct
    wire.fail_schema = schema
    doc = post(client, '/dynamic/problems', dict(statement=STATEMENT, max_score='10', correction_mode='DYNAMIC'), 201)
    base = '/dynamic/problems/' + doc['problem']['problem_id']
    doc = post(client, base + '/preparations', dict(expected_revision=doc['revision']), 201)
    if schema == 'PreparationProposal':
        assert doc['current_preparation']['status'] == 'FAILED'
    else:
        prep = doc['current_preparation']
        body = dict(expected_revision=doc['revision'], preparation_id=prep['preparation_id'])
        failed = client.post(base + '/rubric-suggestion', json=body)
        assert failed.status_code == 503 and 'liberação operacional' in failed.json()['detail']['message']
    saved = factory('direct.teacher').get(base).json()
    assert saved['statements'] == doc['statements'] and not saved['rubrics'] and not saved['approvals']
    assert len(wire.calls) == ['PreparationProposal', 'SuggestedRubric', 'SemanticReview'].index(schema) + 1
    assert wire.gate._state()['halted']


@pytest.mark.parametrize('failure', ['incomplete', 'invalid'])
def test_reviewer_failure_withholds_completed_grade_and_is_idempotent(direct, wire, failure):
    client, factory, _ = direct
    doc = create_dynamic(client)
    case = receive(client, doc['problem']['problem_id'], SOLUTIONS['correct'])
    run = audit(client, case)
    assert run['result']['score'] == 10
    setattr(wire, 'fail_schema' if failure == 'incomplete' else 'invalid_schema', 'rubric_decision')
    base = f"/dynamic/attempts/{case['case_id']}/audits/{run['audit_run_id']}"
    before = len(wire.calls)
    review = post(client, base + '/independent-reviews', dict(execution_key='failed-review'), 201)
    rec = post(client, base + '/reconciliations', dict(independent_review_id=review['review']['review_id']), 201)['reconciliation']
    assert rec['reconciled_suggested_score'] is None and rec['technical_uncertainty']
    assert len(wire.calls) == before + 1 and wire.gate._state()['halted']
    assert post(client, base + '/independent-reviews', dict(execution_key='failed-review'), 201) == review
    assert len(wire.calls) == before + 1
    assert factory('direct.teacher').get(base + '/reconciliations').json()[0]['reconciliation'] == rec
    assert client.get(f"/tme/cases/{case['case_id']}/decision").json() is None


def test_invalid_credit_response_halts_and_never_awards_invented_points(direct, wire):
    client, _, _ = direct
    doc = create_dynamic(client)
    wire.invalid_schema = 'dynamic_credit_decision'
    case = receive(client, doc['problem']['problem_id'], SOLUTIONS['partial'])
    run = audit(client, case)
    assert run['result']['score'] is None
    assert wire.gate._state()['halt']['failure_kind'] == 'content_validation_error'
    assert len(wire.calls) == 5
