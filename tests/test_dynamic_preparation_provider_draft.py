"""Offline provider-contract regressions. The OpenAI client is a test double.

No test calls a paid provider, authorizes LIVE, modifies a ledger, grades a
student, or certifies mathematics. Real local models/adapter/schema code run.
"""
from copy import deepcopy
import json
import socket
import sys
from types import SimpleNamespace

import pytest
from pydantic import BaseModel, ConfigDict

from confia_lean_auditor.dynamic import provider as P
from confia_lean_auditor.dynamic.preparation_draft import (
    ADAPTER_VERSION, DRAFT_VERSION, PreparationDraft, compile_preparation_draft,
)
from confia_lean_auditor.dynamic.preparation_models import PreparationProposal


def draft_data():
    # Synthetic new-contract response, not call 116/117 or real model evidence.
    return {
        'mathematical_domain': 'Álgebra',
        'normalized_problem': 'Resolva 2*(t-3)=4 em R.',
        'data': ['2*(t-3)=4'], 'assumptions': [],
        'objects': [{'name': 't', 'domain': 'R', 'constraints': []}],
        'target': 'Encontrar as soluções reais.', 'expects_unique_result': True,
        'strategies': [{
            'label': 'Distributiva', 'description': 'Expandir e isolar t.',
            'solutions': [{
                'steps': [
                    {'text': 'Identidade distributiva.', 'depends_on_steps': [],
                     'mathematical_objects': ['t'],
                     'assertion': {'kind': 'IDENTITY', 'left': '2*(t-3)',
                                   'right': '2*t-6', 'variable': 't'}},
                    {'text': 'Equação sob a hipótese original.',
                     'depends_on_steps': [1], 'mathematical_objects': ['t'],
                     'assertion': {'kind': 'CONDITIONAL_EQUATION',
                                   'left': '2*t-6', 'right': '4', 'variable': 't',
                                   'assumptions': ['2*(t-3)=4']}},
                    {'text': 'Conjunto completo proposto.', 'depends_on_steps': [],
                     'mathematical_objects': ['t'],
                     'assertion': {'kind': 'ROOT_SET', 'left': '2*(t-3)',
                                   'right': '4', 'variable': 't', 'values': ['5']}},
                ],
                'final_result': {'kind': 'ROOT_SET', 'text': 'S={5}',
                                 'values': ['5'], 'supporting_steps': [3]},
                'key_steps': [1, 2, 3], 'uncertainties': [],
            }],
        }], 'warnings': [], 'uncertainties': [],
    }


def legacy_data():
    return compile_preparation_draft(
        PreparationDraft.model_validate(draft_data())).model_dump(mode='json')


def payload():
    return {'statement': {'statement': 'Resolva 2*(t-3)=4 em R.',
                          'title': 'Teste offline', 'max_score': '10'},
            'statement_sha256': 'a' * 64}


@pytest.fixture(autouse=True)
def prevent_external_calls(monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail('External network use is forbidden in provider-contract tests')
    monkeypatch.setattr(socket.socket, 'connect', forbidden)
    monkeypatch.setattr(socket.socket, 'connect_ex', forbidden)
    monkeypatch.setattr(socket, 'create_connection', forbidden)
    monkeypatch.setattr(socket, 'getaddrinfo', forbidden)
    # Names unrelated to this constructor must not activate the new contract.
    monkeypatch.delenv('CONFIA_DYNAMIC_REASONING_EFFORT', raising=False)
    monkeypatch.setenv('CONFIA_DYNAMIC_MODEL', 'gpt-4.1')


@pytest.fixture
def transport(monkeypatch, tmp_path):
    state = SimpleNamespace(requests=[], constructors=[], responses=[], exits=0)

    class FakeClient:
        def __init__(self, **options):
            state.constructors.append(options)
            self.responses = SimpleNamespace(create=self.create)

        def __enter__(self):
            return self

        def __exit__(self, *args):
            state.exits += 1

        def create(self, **request):
            state.requests.append(deepcopy(request))
            if not state.responses:
                pytest.fail('Unexpected extra request: no retry is allowed')
            response = state.responses.pop(0)
            if isinstance(response, Exception):
                raise response
            return response

    monkeypatch.setitem(sys.modules, 'openai', SimpleNamespace(OpenAI=FakeClient))
    monkeypatch.setattr(P, 'provider_available', lambda: True)
    monkeypatch.setattr(P, 'get_repo_root', lambda: tmp_path)
    monkeypatch.setattr(P.subprocess, 'run', lambda *args, **kw:
                        SimpleNamespace(stdout='1' * 40 + '\n'))

    def push(data=None, *, raw=None, status='completed'):
        if raw is None:
            raw = json.dumps(data if data is not None else draft_data(),
                             ensure_ascii=False, indent=2)
        response = SimpleNamespace(output_text=raw, status=status,
                                   id='resp-offline-fixture',
                                   model='gpt-4.1-2025-04-14')
        state.responses.append(response)
        return raw

    state.push = push
    return state


def nested():
    return P.OpenAIPreparationProvider(preparation_contract='draft-v1')


def test_default_preparation_retains_legacy_request_and_response(transport):
    raw = transport.push(legacy_data())
    result, meta = P.OpenAIPreparationProvider().generate('prepare', payload(), PreparationProposal)
    request = transport.requests[0]
    assert request['text']['format']['name'] == 'PreparationProposal'
    assert request['text']['format']['schema'] == P.generation_schema(PreparationProposal.model_json_schema())
    assert request['input'][0]['content'] == P.PROMPTS['prepare']
    assert isinstance(result, PreparationProposal)
    assert meta.raw_output == raw
    assert meta.schema_version == P.PREPARATION_SCHEMA_VERSION
    assert meta.prompt_version == P.PREPARATION_PROMPT_VERSION + ':prepare'


def test_new_contract_is_explicit_and_returns_existing_internal_type(transport):
    raw = transport.push()
    data = payload()
    original = deepcopy(data)
    result, meta = nested().generate('prepare', data, PreparationProposal)
    request = transport.requests[0]
    assert request['text']['format']['name'] == 'PreparationDraft'
    assert request['input'][0]['content'] == P.DRAFT_PREPARATION_PROMPT
    assert json.loads(request['input'][1]['content']) == original
    assert data == original
    assert isinstance(result, PreparationProposal)
    solution = result.candidate_reference_solutions[0]
    assert solution.strategy_id == result.alternative_strategies[0].strategy_id
    assert [c.check.kind for c in solution.claims] == ['EQUALITY', 'NONE', 'ROOT_SET']
    assert solution.final_result.supporting_claim_ids == (solution.claims[2].claim_id,)
    assert meta.raw_output == raw
    assert len(transport.requests) == 1
    assert not transport.responses


def test_wire_response_and_adapter_versions_are_preserved(transport):
    raw = transport.push()
    result, meta = nested().generate('prepare', payload(), PreparationProposal)
    assert meta.prompt_version == P.DRAFT_PREPARATION_PROMPT_VERSION + ':prepare'
    for version in (DRAFT_VERSION, ADAPTER_VERSION, P.PREPARATION_SCHEMA_VERSION):
        assert version in meta.schema_version
    assert meta.output_sha256 == P.canonical_sha256(raw)
    assert meta.input_sha256 == P.canonical_sha256(payload())
    assert json.loads(meta.raw_output)['strategies'] == draft_data()['strategies']
    assert 'strategies' not in result.model_dump(mode='json')
    assert meta.code_sha == '1' * 40
    assert len(meta.code_content_sha256) == 64


def test_transport_limits_and_privacy_flags_remain_unchanged(transport):
    transport.push()
    _, meta = nested().generate('prepare', payload(), PreparationProposal)
    request = transport.requests[0]
    assert request['model'] == 'gpt-4.1'
    assert request['store'] is False
    assert request['max_output_tokens'] == meta.max_output_tokens == 10000
    assert 'reasoning' not in request
    assert request['text']['format']['strict'] is True
    assert transport.constructors == [dict(base_url='https://api.openai.com/v1', timeout=90, max_retries=0)]
    assert transport.exits == 1


def test_nested_schema_is_a_strict_root_object(transport):
    transport.push()
    nested().generate('prepare', payload(), PreparationProposal)
    schema = transport.requests[0]['text']['format']['schema']
    assert schema['type'] == 'object' and 'anyOf' not in schema
    assert 'strategies' in schema['properties']
    assert 'alternative_strategies' not in schema['properties']
    assert 'candidate_reference_solutions' not in schema['properties']
    visited = []

    def inspect(value):
        if isinstance(value, list):
            for v in value:
                inspect(v)
        elif isinstance(value, dict):
            assert 'default' not in value
            if value.get('type') == 'object':
                assert value['additionalProperties'] is False
                assert set(value['required']) == set(value['properties'])
                visited.append(value)
            for v in value.values():
                inspect(v)
    inspect(schema)
    assert len(visited) >= 8
    assert 'anyOf' in schema['$defs']['StepDraft']['properties']['assertion']


@pytest.mark.parametrize('mode', ['', 'draft', 'new', None, True, 2])
def test_unknown_contract_rejected_before_constructing_client(transport, mode):
    with pytest.raises(ValueError, match='unsupported preparation contract'):
        P.OpenAIPreparationProvider(preparation_contract=mode)
    assert not transport.constructors and not transport.requests


@pytest.mark.parametrize('mode', ['legacy', 'draft-v1'])
def test_disabled_provider_still_blocks_both_contracts(transport, monkeypatch, mode):
    monkeypatch.setattr(P, 'provider_available', lambda: False)
    with pytest.raises(P.ProviderFailure) as error:
        P.OpenAIPreparationProvider(preparation_contract=mode).generate('prepare', payload(), PreparationProposal)
    assert error.value.code == 'PROVIDER_NOT_CONFIGURED'
    assert not transport.constructors


def test_no_environment_switch_activates_the_new_contract(transport, monkeypatch):
    monkeypatch.setenv('CONFIA_DYNAMIC_PREPARATION_CONTRACT', 'draft-v1')
    transport.push(legacy_data())
    P.OpenAIPreparationProvider().generate('prepare', payload(), PreparationProposal)
    assert transport.requests[0]['text']['format']['name'] == 'PreparationProposal'


def test_wrong_internal_return_type_rejected_without_request(transport):
    with pytest.raises(P.ProviderFailure) as error:
        nested().generate('prepare', payload(), PreparationDraft)
    assert error.value.code == 'PROVIDER_CONTRACT_MISMATCH'
    assert not transport.constructors


def test_self_study_preparation_keeps_its_existing_contract(transport):
    transport.push(legacy_data())
    result, meta = nested().generate('study_prepare', payload(), PreparationProposal)
    assert isinstance(result, PreparationProposal)
    assert transport.requests[0]['text']['format']['name'] == 'PreparationProposal'
    assert transport.requests[0]['input'][0]['content'] == P.PROMPTS['study_prepare']
    assert meta.prompt_version == P.PREPARATION_PROMPT_VERSION + ':study_prepare'
    assert meta.schema_version == P.PREPARATION_SCHEMA_VERSION


class OtherOutput(BaseModel):
    # A boundary type to ensure unrelated operations are not adapted.
    # Not a replacement for the application's real rubric/review schemas.
    model_config = ConfigDict(extra='forbid')
    marker: str


@pytest.mark.parametrize('operation', ['rubric', 'review_rubric', 'study_rubric', 'study_feedback'])
def test_other_operations_do_not_use_the_draft_prompt_or_adapter(transport, operation):
    raw = transport.push({'marker': 'test-only'})
    result, meta = nested().generate(operation, payload(), OtherOutput)
    assert result.marker == 'test-only'
    assert transport.requests[0]['input'][0]['content'] == P.PROMPTS[operation]
    assert transport.requests[0]['text']['format']['name'] == 'OtherOutput'
    assert meta.raw_output == raw and meta.schema_version == 'OtherOutput.v1'


@pytest.mark.parametrize('raw', ['{', '[]', 'null', '{}', '"text"'])
def test_invalid_wire_output_is_rejected_without_retry(transport, raw):
    transport.push(raw=raw)
    with pytest.raises(P.ProviderFailure) as error:
        nested().generate('prepare', payload(), PreparationProposal)
    assert error.value.code == 'PROVIDER_INVALID_OUTPUT'
    assert error.value.provenance.raw_output == raw
    assert len(transport.requests) == 1


def test_legacy_json_is_not_repaired_or_accepted_as_draft(transport):
    raw = transport.push(legacy_data())
    with pytest.raises(P.ProviderFailure) as error:
        nested().generate('prepare', payload(), PreparationProposal)
    assert error.value.code == 'PROVIDER_INVALID_OUTPUT'
    assert error.value.provenance.raw_output == raw
    assert len(transport.requests) == 1


@pytest.mark.parametrize('mutation', ['future_reference', 'missing_step', 'unknown_assertion', 'trust_result'])
def test_local_contract_failures_keep_the_original_rejected_output(transport, mutation):
    data = draft_data()
    solution = data['strategies'][0]['solutions'][0]
    if mutation == 'future_reference':
        solution['steps'][0]['depends_on_steps'] = [2]
    elif mutation == 'missing_step':
        solution['final_result']['supporting_steps'] = [40]
    elif mutation == 'unknown_assertion':
        solution['steps'][0]['assertion']['kind'] = 'AUTO_VERIFY'
    else:
        data['trust_state'] = 'CHECKED_WITHIN_SCOPE'
    raw = transport.push(data)
    with pytest.raises(P.ProviderFailure) as error:
        nested().generate('prepare', payload(), PreparationProposal)
    assert error.value.code == 'PROVIDER_INVALID_OUTPUT'
    assert error.value.provenance.raw_output == raw
    assert len(transport.requests) == 1


@pytest.mark.parametrize('status', ['incomplete', 'failed', 'cancelled', 'in_progress'])
def test_noncompleted_response_never_reaches_adapter(transport, monkeypatch, status):
    from confia_lean_auditor.dynamic import preparation_draft as D
    monkeypatch.setattr(D, 'compile_preparation_draft', lambda draft:
                        pytest.fail('Incomplete response reached adapter'))
    raw = transport.push(status=status)
    with pytest.raises(P.ProviderFailure) as error:
        nested().generate('prepare', payload(), PreparationProposal)
    assert error.value.code == 'PROVIDER_INCOMPLETE_OR_REFUSED'
    assert error.value.provenance.raw_output == raw
    assert len(transport.requests) == 1


def test_empty_completed_response_is_not_a_valid_preparation(transport):
    transport.push(raw='')
    with pytest.raises(P.ProviderFailure) as error:
        nested().generate('prepare', payload(), PreparationProposal)
    assert error.value.code == 'PROVIDER_INCOMPLETE_OR_REFUSED'
    assert len(transport.requests) == 1


def test_adapter_failure_keeps_wire_provenance_without_retry(transport, monkeypatch):
    from confia_lean_auditor.dynamic import preparation_draft as D
    def reject(draft):
        raise ValueError('local adapter rejection')
    monkeypatch.setattr(D, 'compile_preparation_draft', reject)
    raw = transport.push()
    with pytest.raises(P.ProviderFailure) as error:
        nested().generate('prepare', payload(), PreparationProposal)
    assert error.value.code == 'PROVIDER_INVALID_OUTPUT'
    assert error.value.provenance.raw_output == raw
    assert len(transport.requests) == 1


def test_false_identity_is_left_for_the_existing_checker_not_silently_fixed(transport):
    data = draft_data()
    step = data['strategies'][0]['solutions'][0]['steps'][0]
    step['assertion'] = {'kind': 'IDENTITY', 'left': 't', 'right': '5', 'variable': 't'}
    transport.push(data)
    result, _ = nested().generate('prepare', payload(), PreparationProposal)
    check = result.candidate_reference_solutions[0].claims[0].check
    assert (check.kind, check.left, check.right) == ('EQUALITY', 't', '5')
    assert not hasattr(result, 'trust_state')
    assert not hasattr(result, 'formal_status')


def test_invalid_legacy_strategy_still_fails_under_default_contract(transport):
    data = legacy_data()
    data['candidate_reference_solutions'][0]['strategy_id'] = 'missing_strategy'
    raw = transport.push(data)
    with pytest.raises(P.ProviderFailure) as error:
        P.OpenAIPreparationProvider().generate('prepare', payload(), PreparationProposal)
    assert error.value.code == 'PROVIDER_INVALID_OUTPUT'
    assert error.value.provenance.raw_output == raw
    assert len(transport.requests) == 1


def test_transport_failure_remains_sanitized_and_is_not_retried(transport, capsys):
    secret = 'DO-NOT-LOG-local-test-value'
    transport.responses.append(RuntimeError(secret))
    with pytest.raises(P.ProviderFailure) as error:
        nested().generate('prepare', payload(), PreparationProposal)
    assert error.value.code == 'PROVIDER_REQUEST_FAILED'
    assert error.value.provenance is None
    assert secret not in str(error.value)
    captured = capsys.readouterr()
    assert secret not in captured.out + captured.err
    assert len(transport.requests) == 1
