"""A only-after-human-consent eligibility rule for the historical LIVE 130.

Synthetic events only. No ledger access and no provider/network calls.
"""
from pathlib import Path
import runpy
import pytest

RULES = runpy.run_path(str(Path(__file__).resolve().parents[1] /
                           'scripts' / 'run_teacher_direct_live.py'),
                       run_name='confia_130_policy_test')
recoverable = RULES['recoverable_operation']


def incident():
    halt = dict(kind='halted', call=130, failure_kind='content_validation_error',
                error_type='ProviderFailure')
    response = dict(kind='response', call=130, group='preparation',
                    schema_name='SuggestedRubric', model='gpt-4.1', status='completed',
                    http_status=200, input_tokens=4173, output_tokens=1606,
                    max_output_tokens=10000)
    prior_consent = dict(starting_calls=128,
                         problem_id='dyn_a7302d5b81ff45fe8ff3deba86efed90',
                         rubric_schema_version='SuggestedRubric.v2',
                         authorization_scope='existing_teacher_workflows_SPECIALIZED_and_DYNAMIC')
    return halt, response, prior_consent


def test_exact_historical_validation_error_requires_new_operator_consent():
    halt, response, consent = incident()
    assert recoverable(halt, response, consent)
    # Eligibility is NOT authorization: the CLI must still validate a fresh
    # reviewed plan and append an independent operator consent to the ledger.


@pytest.mark.parametrize('field,value', [
    ('call', 129), ('error_type', 'DemoBudgetError'),
    ('failure_kind', 'provider_refusal'), ('failure_kind', 'request_validation_error'),
    ('failure_kind', 'manual_stop'),
])
def test_other_halt_states_are_blocked(field, value):
    halt, response, consent = incident()
    halt[field] = value
    assert not recoverable(halt, response, consent)


@pytest.mark.parametrize('field,value', [
    ('call', 131), ('schema_name', 'SemanticReview'), ('model', 'other'),
    ('status', 'incomplete'), ('http_status', 429),
    ('input_tokens', 2), ('output_tokens', 0), ('max_output_tokens', 12000),
    ('incomplete_reason', 'max_output_tokens'), ('refusal', True),
    ('provider_error_code', 'invalid_request_error'),
    ('provider_error_type', 'safety_violation'),
])
def test_other_provider_responses_are_blocked(field, value):
    halt, response, consent = incident()
    response[field] = value
    assert not recoverable(halt, response, consent)


@pytest.mark.parametrize('field,value', [
    ('starting_calls', 125), ('problem_id', 'dyn_' + 'a'*32),
    ('rubric_schema_version', 'SuggestedRubric.v1'),
    ('authorization_scope', 'other'),
])
def test_unbound_previous_consent_is_blocked(field, value):
    halt, response, consent = incident()
    consent[field] = value
    assert not recoverable(halt, response, consent)


def test_missing_prior_consent_is_blocked():
    halt, response, _ = incident()
    assert not recoverable(halt, response, None)


def test_generic_invalid_rubric_still_blocked():
    halt, response, consent = incident()
    halt['call'] = 131
    response['call'] = 131
    assert not recoverable(halt, response, consent)


def test_original_incomplete_rule_preserved():
    halt = dict(failure_kind='provider_incomplete')
    response = dict(status='incomplete', http_status=200,
                    incomplete_reason='max_output_tokens')
    assert recoverable(halt, response, None)
    response['refusal'] = True
    assert not recoverable(halt, response, None)


def test_old_session_interruption_requires_previous_window():
    assert not recoverable(None, None, None)
    assert recoverable(None, None, dict(starting_calls=128))
