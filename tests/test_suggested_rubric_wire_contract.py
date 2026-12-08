"""Offline regressions for the Decimal wire gap confirmed in calls 126/128.

The frozen schema contains no mathematical input or provider response. Its two
unbounded Decimal patterns reconstructed both incident request hashes exactly.
Network is forbidden; a real SDK uses MockTransport for response simulations.
"""
from copy import deepcopy
import json
from pathlib import Path
import re
import socket
from types import SimpleNamespace

import httpx
import openai
import pytest
from pydantic import ValidationError

from confia_lean_auditor.dynamic import provider as P
from confia_lean_auditor.dynamic.models import SuggestedRubric, CreditLevel
from confia_lean_auditor.dynamic.preparation_models import PreparationProposal, SemanticReview
from test_dynamic_preparation_provider_draft import legacy_data


HISTORICAL = Path(__file__).parent / 'fixtures' / 'suggested_rubric_wire_126_128.json'


def rubric():
    """Complete synthetic wire response: fractional credit + nullable thresholds."""
    return dict(max_score='10', warnings=[], criteria=[
        dict(criterion_id='method', title='Método', description='Justificar a transformação.',
             max_points='4', order=1, dependencies=[], dependency_rules=[],
             credit_levels=[dict(level_id='initial', points='1.5', description='Etapa inicial válida.')],
             notes='', teacher_guidance='', evidence=None),
        dict(criterion_id='result', title='Resultado', description='Concluir o resultado.',
             max_points='6', order=2, dependencies=['method'], credit_levels=[],
             dependency_rules=[dict(criterion_id='method', kind='MATHEMATICAL',
                                    condition='Justificar a etapa inicial.', minimum_points='1.5')],
             notes='', teacher_guidance='', evidence=None),
    ])


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    def deny(*args, **kwargs):
        pytest.fail('Real network is forbidden')
    for name in ('connect', 'connect_ex'):
        monkeypatch.setattr(socket.socket, name, deny)
    monkeypatch.setattr(socket, 'create_connection', deny)
    monkeypatch.setattr(socket, 'getaddrinfo', deny)
    monkeypatch.setenv('CONFIA_DYNAMIC_LLM_ENABLED', '1')
    monkeypatch.setenv('CONFIA_DYNAMIC_MODEL', 'gpt-4.1')
    monkeypatch.setenv('OPENAI_API_KEY', 'offline-only')
    monkeypatch.delenv('CONFIA_DYNAMIC_REASONING_EFFORT', raising=False)


def test_historical_decimal_gap_is_reproducible_and_now_bounded():
    old = json.loads(HISTORICAL.read_text())
    new = P.generation_schema(SuggestedRubric.model_json_schema())
    long_spelling = '0' * 20000 + '1.50' + '0' * 20000
    # Existing local validation accepts the numerical value: 1.50. The old wire
    # grammar allows its representation to grow without any additional credit.
    assert CreditLevel(level_id='partial', points=long_spelling, description='Synthetic').points == 1.5
    for name, field in [('CreditLevel', 'points'), ('DependencyRule', 'minimum_points')]:
        old_field = old['$defs'][name]['properties'][field]
        old_pattern = next(n['pattern'] for n in old_field['anyOf'] if n['type'] == 'string')
        assert re.fullmatch(old_pattern, long_spelling)
        field_schema = new['$defs'][name]['properties'][field]
        value_schema = field_schema['anyOf'][0] if field == 'minimum_points' else field_schema
        assert value_schema['type'] == 'string'
        assert not re.fullmatch(value_schema['pattern'], long_spelling)


def test_only_two_historical_fields_change_and_source_schema_is_not_mutated():
    source = SuggestedRubric.model_json_schema()
    frozen = deepcopy(source)
    result = P.generation_schema(source)
    expected = json.loads(HISTORICAL.read_text())
    assert P.generation_schema(expected) == result  # Same fix for historical/current Pydantic shapes.
    for name, field in [('CreditLevel', 'points'), ('DependencyRule', 'minimum_points')]:
        expected['$defs'][name]['properties'][field] = result['$defs'][name]['properties'][field]
    assert result == expected
    assert source == frozen
    for typ in (PreparationProposal, SemanticReview):
        assert P.generation_schema(typ.model_json_schema()) == P.strict_schema(typ.model_json_schema())


@pytest.mark.parametrize('value', ['0', '0.25', '1.5', '10', '1000', '1000.00'])
def test_score_spellings_are_consistent(value):
    schema = P.generation_schema(SuggestedRubric.model_json_schema())
    fields = [schema['properties']['max_score'],
              schema['$defs']['RubricCriterion']['properties']['max_points'],
              schema['$defs']['CreditLevel']['properties']['points'],
              schema['$defs']['DependencyRule']['properties']['minimum_points']['anyOf'][0]]
    assert all(f == fields[0] for f in fields)
    assert re.fullmatch(fields[0]['pattern'], value)


@pytest.mark.parametrize('value', ['NaN', 'Infinity', '1e2', '+1', '-1', '.5', '01.50', '1.234', '10000', '1.5000'])
def test_generation_rejects_noncanonical_spellings(value):
    schema = P.generation_schema(SuggestedRubric.model_json_schema())
    for name, field in [('CreditLevel', 'points'), ('DependencyRule', 'minimum_points')]:
        item = schema['$defs'][name]['properties'][field]
        item = item['anyOf'][0] if field == 'minimum_points' else item
        assert not re.fullmatch(item['pattern'], value)


def test_nullable_threshold_and_required_fields_are_preserved():
    schema = P.generation_schema(SuggestedRubric.model_json_schema())
    threshold = schema['$defs']['DependencyRule']['properties']['minimum_points']
    assert threshold['anyOf'][1] == {'type': 'null'}
    for obj in [schema, *schema['$defs'].values()]:
        assert obj['additionalProperties'] is False
        assert obj['required'] == list(obj['properties'])
        assert all('default' not in value for value in obj['properties'].values())
    data = rubric()
    data['criteria'][1]['dependency_rules'][0]['minimum_points'] = None
    SuggestedRubric.model_validate(data)


@pytest.mark.parametrize('kind', ['positive', 'precision', 'partial_max', 'total', 'cycle', 'threshold_max', 'procedural'])
def test_local_scoring_checks_remain_authoritative(kind):
    data = rubric()
    first, second = data['criteria']
    if kind == 'positive': first['credit_levels'][0]['points'] = '0'
    elif kind == 'precision': first['credit_levels'][0]['points'] = '1.234'
    elif kind == 'partial_max': first['credit_levels'][0]['points'] = '4'
    elif kind == 'total': data['max_score'] = '11'
    elif kind == 'cycle': first['dependencies'] = ['result']
    elif kind == 'threshold_max': second['dependency_rules'][0]['minimum_points'] = '5'
    elif kind == 'procedural': second['dependency_rules'][0]['kind'] = 'PROCEDURAL'
    with pytest.raises(ValidationError):
        SuggestedRubric.model_validate(data)


@pytest.fixture
def sdk(monkeypatch):
    state = SimpleNamespace(requests=[], replies=[], constructors=[])
    real = openai.OpenAI
    def handle(request):
        state.requests.append(json.loads(request.content))
        assert state.replies, 'No automatic retry is allowed'
        return httpx.Response(200, json=state.replies.pop(0))
    def client(**kwargs):
        state.constructors.append(kwargs)
        return real(**kwargs, http_client=httpx.Client(transport=httpx.MockTransport(handle)))
    monkeypatch.setattr(openai, 'OpenAI', client)
    def reply(data, status='completed'):
        text = json.dumps(data, ensure_ascii=False)
        state.replies.append(dict(id='resp_offline', model='gpt-4.1', object='response', created_at=1,
            status=status, incomplete_details=dict(reason='max_output_tokens') if status == 'incomplete' else None,
            usage=dict(input_tokens=10, output_tokens=0 if status == 'incomplete' else 100,
                       total_tokens=10 if status == 'incomplete' else 110),
            output=[] if data is None else [dict(type='message', id='msg_offline', role='assistant', status='completed',
                        content=[dict(type='output_text', text=text, annotations=[])])]))
    state.reply = reply
    return state


def test_real_sdk_assembly_keeps_limits_prompts_and_transport_equal(sdk):
    samples = [('prepare', legacy_data(), PreparationProposal), ('rubric', rubric(), SuggestedRubric)]
    for op, data, typ in samples:
        sdk.reply(data)
        _, meta = P.OpenAIPreparationProvider().generate(op, {'statement': 'Synthetic'}, typ)
        request = sdk.requests[-1]
        assert set(request) == {'model', 'store', 'max_output_tokens', 'input', 'text'}
        assert request['model'] == 'gpt-4.1' and request['store'] is False and request['max_output_tokens'] == 10000
        assert request['input'] == [dict(role='system', content=P.PROMPTS[op]),
                                    dict(role='user', content=json.dumps({'statement': 'Synthetic'}, ensure_ascii=False))]
        assert request['text']['format'] == dict(type='json_schema', name=typ.__name__, strict=True,
                                                 schema=P.generation_schema(typ.model_json_schema()))
        assert meta.schema_version == ('PreparationProposal.v2' if op == 'prepare' else 'SuggestedRubric.v2')
    assert len(sdk.requests) == 2
    assert all(c == dict(base_url='https://api.openai.com/v1', timeout=90, max_retries=0) for c in sdk.constructors)


@pytest.mark.parametrize('operation', ['rubric', 'study_rubric'])
def test_fractional_rubric_success_roundtrip(sdk, operation):
    sdk.reply(rubric())
    value, meta = P.OpenAIPreparationProvider().generate(operation, {}, SuggestedRubric)
    assert value.max_score == 10 and value.criteria[0].credit_levels[0].points == 1.5
    assert value.criteria[1].dependency_rules[0].minimum_points == 1.5
    assert meta.schema_version == 'SuggestedRubric.v2'
    assert len(meta.raw_output.encode()) < 2000  # A concise valid example, not a token estimate.


@pytest.mark.parametrize('data', [None, rubric()])
def test_incomplete_never_becomes_success_even_with_valid_content(sdk, data):
    sdk.reply(data, status='incomplete')
    with pytest.raises(P.ProviderFailure) as exc:
        P.OpenAIPreparationProvider().generate('rubric', {}, SuggestedRubric)
    assert exc.value.code == 'PROVIDER_INCOMPLETE_OR_REFUSED'
    assert len(sdk.requests) == 1 and len(sdk.constructors) == 1


def test_completed_but_invalid_rubric_is_rejected_without_retry(sdk):
    data = rubric()
    data['criteria'][0]['credit_levels'][0]['points'] = '4'
    sdk.reply(data)
    with pytest.raises(P.ProviderFailure) as exc:
        P.OpenAIPreparationProvider().generate('rubric', {}, SuggestedRubric)
    assert exc.value.code == 'PROVIDER_INVALID_OUTPUT'
    assert len(sdk.requests) == 1
