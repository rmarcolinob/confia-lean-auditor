"""Offline representation regression: archived response versus labelled manual control.

No provider is used. Passing the control is not evidence of improved LLM output.
"""
from fractions import Fraction
import json
from pathlib import Path

import pytest
from confia_lean_auditor.dynamic.preparation_models import (
    PreparationProposal, PreparationAnalysis, CheckSpec)
from confia_lean_auditor.dynamic.verification import analyze, check_claim, VERSION
from confia_lean_auditor.dynamic.provider import (
    PROMPTS, PREPARATION_PROMPT_VERSION, PREPARATION_SCHEMA_VERSION, generation_schema)

FIXTURES = Path(__file__).parent / 'fixtures'


def fixture(name):
    return json.loads((FIXTURES / ('dynamic_preparation_' + name + '.json')).read_text())


def control():
    return PreparationProposal.model_validate(fixture('manual_control')['proposal'])


def checked(kind, left='', right='', variable='', values=()):
    claim = control().candidate_reference_solutions[0].claims[-1]
    return check_claim(claim.model_copy(update={'check': CheckSpec(
        kind=kind, left=left, right=right, variable=variable, values=values)}))


def test_archived_call116_reproduces_exact_analysis_without_repair():
    data = fixture('call116')
    assert data['provenance']['prompt_version'] == 'dynamic-dy2.v1:prepare'
    assert data['provenance']['schema_version'] == 'PreparationProposal.v1'
    original = PreparationProposal.model_validate(data['proposal'])
    before = original.model_dump_json()
    result = analyze(original)
    historical = PreparationAnalysis.model_validate(data['historical_analysis'])
    expected = historical.model_dump(mode='json')
    for c in expected['verifier_plan']:
        c['verifier_version'] = VERSION
    assert result.model_dump(mode='json') == expected
    assert original.model_dump_json() == before
    assert {c.claim_id for c in result.verifier_plan if c.status == 'CONTRADICTED'} == {'c2','c3','c4'}
    assert not any(c.final_result_verified for c in result.candidate_checks)
    assert result.trust_state == 'HUMAN_REVIEW_REQUIRED'
    # Parsing old analysis does not recompute it or change its verifier version.
    assert {c.verifier_version for c in historical.verifier_plan} == {'dynamic-exact-polynomial.v1'}
    assert not historical.automatic_correction_allowed


def test_manual_control_checks_math_but_keeps_conditional_steps_and_source_pending():
    result = analyze(control())
    statuses = {c.claim_id:c.status for c in result.verifier_plan}
    assert statuses == dict(c1='VERIFIED_WITHIN_SCOPE',c2='UNVERIFIED',c3='UNVERIFIED',
        c4='UNVERIFIED',c5='VERIFIED_WITHIN_SCOPE',complete_roots='VERIFIED_WITHIN_SCOPE')
    assert {'UNVERIFIED_CLAIM','FINAL_RESULT_SOURCE_UNVERIFIED','FINAL_RESULT_UNVERIFIED'} <= {w.code for w in result.warnings if w.requires_review}
    assert result.trust_state == 'HUMAN_REVIEW_REQUIRED'
    assert not result.candidate_checks[0].final_result_verified
    assert not result.automatic_correction_allowed
    assert all(c.formal_status == 'FORMAL_NOT_ATTEMPTED' for c in result.verifier_plan)


@pytest.mark.parametrize('left,right,status',[
    ('3*(x-2)','3*x-6','VERIFIED_WITHIN_SCOPE'),
    ('3*(7-2)','15','VERIFIED_WITHIN_SCOPE'),
    ('3*x-6','15','CONTRADICTED'),('3*x','21','CONTRADICTED'),('x','7','CONTRADICTED'),
    ('3*(8-2)','15','CONTRADICTED'),('3*(x-2)','3*x-5','CONTRADICTED'),
])
def test_identity_and_numeric_equality_are_not_conditional_equations(left,right,status):
    assert checked('EQUALITY',left,right).status == status


@pytest.mark.parametrize('left,right,values,status',[
    ('3*(x-2)','15',['7'],'VERIFIED_WITHIN_SCOPE'),
    ('3*(x-2)','15',['8'],'CONTRADICTED'),
    ('x^2','4',['2'],'CONTRADICTED'),
    ('x^2','4',['-2','2'],'VERIFIED_WITHIN_SCOPE'),
    ('0*x','0',['7'],'UNVERIFIED'),('0*x','1',['7'],'CONTRADICTED'),
    ('0*x','0',[],'UNVERIFIED'),('0*x','1',[],'UNVERIFIED'),
])
def test_root_sets_and_degenerate_cases(left,right,values,status):
    assert checked('ROOT_SET',left,right,'x',values).status == status


@pytest.mark.parametrize('a,b,c',[('1','0','5'),('2','-3','4'),('-3','2','15'),('1/2','-2','3/4'),('7','11','-9'),('-2/3','5/4','1/6')])
def test_generic_nonzero_linear_coefficients(a,b,c):
    solution = Fraction(b) + Fraction(c)/Fraction(a)
    left = '('+a+')*(x-('+b+'))'
    assert checked('ROOT_SET',left,c,'x',[str(solution)]).status == 'VERIFIED_WITHIN_SCOPE'
    assert checked('ROOT_SET',left,c,'x',[str(solution+1)]).status == 'CONTRADICTED'


def test_correct_substitution_never_proves_complete_root_set():
    p = control().model_dump(mode='json')
    p['candidate_reference_solutions'][0]['final_result']['supporting_claim_ids'] = ['c5']
    result = analyze(PreparationProposal.model_validate(p))
    assert not result.candidate_checks[0].final_result_verified
    assert 'FINAL_RESULT_UNVERIFIED' in {w.code for w in result.warnings}


@pytest.mark.parametrize('equation,root',[('x','7'),('x','8')])
def test_other_equation_cannot_certify_source_even_with_consistent_model_prose(equation,root):
    p = control().model_dump(mode='json')
    solution = p['candidate_reference_solutions'][0]
    claim = solution['claims'][-1]
    claim['check'].update(left=equation,right=root,values=[root])
    claim['text'] = 'O modelo afirma que este é o conjunto completo da questão original.'
    solution['claims'] = [claim]
    solution['final_result'].update(values=[root],supporting_claim_ids=[claim['claim_id']])
    p['alternative_strategies'][0]['expected_key_claim_ids'] = [claim['claim_id']]
    result = analyze(PreparationProposal.model_validate(p))
    assert result.verifier_plan[0].status == 'VERIFIED_WITHIN_SCOPE'
    assert not result.candidate_checks[0].final_result_verified
    assert result.trust_state == 'HUMAN_REVIEW_REQUIRED'
    assert 'FINAL_RESULT_SOURCE_UNVERIFIED' in {w.code for w in result.warnings}


@pytest.mark.parametrize('kind,left,right',[('NONE','',''),('EQUALITY','sin(x)','0'),('ROOT_SET','1/(x-2)','3')])
def test_unsupported_claims_remain_unverified(kind,left,right):
    assert checked(kind,left,right,'x',['7'] if kind=='ROOT_SET' else []).status == 'UNVERIFIED'


def test_wire_descriptions_versioned_without_new_required_fields():
    schema = generation_schema(PreparationProposal.model_json_schema())
    spec = schema['$defs']['CheckSpec']
    assert set(spec['required']) == {'kind','left','right','variable','values'}
    assert spec['properties']['kind']['enum'] == ['EQUALITY','ROOT_SET','NONE']
    assert 'unconditional' in spec['properties']['kind']['description']
    assert 'does not establish completeness' in spec['properties']['values']['description']
    assert PREPARATION_PROMPT_VERSION == 'dynamic-preparation.v2'
    assert PREPARATION_SCHEMA_VERSION == 'PreparationProposal.v2'
    for operation in ('prepare','study_prepare'):
        assert 'INVALID identity' in PROMPTS[operation]
        assert 'Dependencies do not supply assumptions' in PROMPTS[operation]
    assert '3*(x-2)' not in PROMPTS['prepare']  # instructional examples are different


def test_source_binding_uses_sealed_statement_not_model_prose():
    from test_dynamic_dy2 import proposal
    p = PreparationProposal.model_validate(proposal())
    result = analyze(p,source_statement='Resolva em R: x²-5x+6=0.')
    assert result.candidate_checks[0].final_result_verified
    assert result.trust_state == 'CHECKED_WITHIN_SCOPE'
    # Same root values are not a proof that the original equation was checked.
    for statement in ('Resolva em R: x²-4=0.',
                      'Resolva em R: 2*x²-10*x+12=0.',
                      'Resolva em R: x²-5x+6=0, com x>2.',
                      'Resolva em R: 0*x=0.',
                      'Resolva x²-5x+6=0.'):
        result = analyze(p,source_statement=statement)
        assert not result.candidate_checks[0].final_result_verified
        assert result.trust_state == 'HUMAN_REVIEW_REQUIRED'


def test_all_exact_manual_checks_bind_only_in_existing_closed_source_grammar():
    p = control().model_dump(mode='json')
    # Separate complete control: don't pretend to have checked transformations.
    solution = p['candidate_reference_solutions'][0]
    solution['claims'] = [solution['claims'][-1]]
    p['alternative_strategies'][0]['expected_key_claim_ids'] = ['complete_roots']
    proposal = PreparationProposal.model_validate(p)
    exact = analyze(proposal,source_statement='Resolva em R: 3*(x-2)=15.')
    assert exact.candidate_checks[0].final_result_verified
    assert exact.trust_state == 'CHECKED_WITHIN_SCOPE'
    # The actual call 116 source has further obligations and is outside that grammar.
    actual = analyze(proposal,source_statement=fixture('call116')['statement'])
    assert not actual.candidate_checks[0].final_result_verified
    assert actual.trust_state == 'HUMAN_REVIEW_REQUIRED'


def test_correct_final_root_check_does_not_hide_contradicted_steps():
    p = fixture('call116')['proposal']
    solution = p['candidate_reference_solutions'][0]
    root = control().model_dump(mode='json')['candidate_reference_solutions'][0]['claims'][-1]
    solution['claims'].append(root)
    solution['final_result']['supporting_claim_ids'] = ['complete_roots']
    result = analyze(PreparationProposal.model_validate(p),source_statement='Resolva em R: 3*(x-2)=15.')
    assert result.candidate_checks[0].status == 'CONTRADICTED'
    assert {c.claim_id for c in result.verifier_plan if c.status=='CONTRADICTED'} == {'c2','c3','c4'}
    assert result.trust_state == 'HUMAN_REVIEW_REQUIRED'


@pytest.mark.parametrize('statement,expected_status',[
    ('Resolva em R: x²-5x+6=0.','READY_FOR_REVIEW'),
    ('Resolva em R: x²-4=0.','REVIEW_REQUIRED'),
])
def test_teacher_service_binds_original_statement_not_provider_interpretation(tmp_path,statement,expected_status):
    from test_dynamic_dy2 import ControlledProvider, proposal
    from test_dynamic_dy1 import ACTOR
    from confia_lean_auditor.dynamic.models import CreateProblem, PreparationRequest
    from confia_lean_auditor.dynamic.preparation import PreparationService
    from confia_lean_auditor.dynamic.store import DynamicStore
    store = DynamicStore(tmp_path/'dynamic')
    doc = store.create(CreateProblem(statement=statement,max_score='10',correction_mode='DYNAMIC'),ACTOR)
    candidate = proposal()
    candidate['normalized_problem'] = 'Resolva em R: x²-5x+6=0.'
    provider = ControlledProvider(preparation=candidate)
    result = PreparationService(store,provider).start(doc['problem']['problem_id'],
        PreparationRequest(expected_revision=doc['revision']),ACTOR)
    assert result['current_preparation']['status'] == expected_status
    assert provider.calls[0][1]['statement']['statement'] == statement
    assert not result['rubrics'] and not result['approvals']
    assert result['statements'][-1]['max_score'] == doc['statements'][-1]['max_score']


# Retain the old mismatched-reference counterexample explicitly: aligning the
# readiness fixtures must not remove proof that student scoring ignores candidates.
from test_dynamic_dy3 import setup


@pytest.mark.parametrize('student_solution,expected_score',[
    ('y²-7y+12=0; (y-3)(y-4)=0; S={3,4}; 2*3^2-14*3+24=0; 2*4^2-14*4+24=0',10),
    ('y=9',0),
])
def test_unrelated_reference_remains_pending_and_does_not_change_student_score(setup,student_solution,expected_score):
    from test_dynamic_dy2 import ControlledProvider, proposal
    from test_dynamic_dy3 import ACTOR,QUESTION,CRITERIA,grade
    from confia_lean_auditor.dynamic.models import CreateProblem,PreparationRequest,SaveRubric,ApproveRubric
    from confia_lean_auditor.dynamic.preparation import PreparationService
    from confia_lean_auditor.dynamic.store import dynamic_store
    store=dynamic_store()
    doc=store.create(CreateProblem(statement=QUESTION,max_score='10',correction_mode='DYNAMIC'),ACTOR)
    doc=PreparationService(store,ControlledProvider(preparation=proposal())).start(doc['problem']['problem_id'],
        PreparationRequest(expected_revision=doc['revision']),ACTOR)
    prep=doc['current_preparation']
    assert prep['proposal']['candidate_reference_solutions'][0]['final_result']['values']==['2','3']
    assert prep['status']=='REVIEW_REQUIRED'
    assert not prep['analysis']['candidate_checks'][0]['final_result_verified']
    doc=store.save_rubric(doc['problem']['problem_id'],SaveRubric(expected_revision=doc['revision'],
        statement_version=1,max_score='10',criteria=CRITERIA),ACTOR)
    doc=store.approve(doc['problem']['problem_id'],doc['rubrics'][-1]['rubric_id'],
        ApproveRubric(expected_revision=doc['revision'],acknowledge_warnings=True),ACTOR)
    result=grade(setup[0],doc,student_solution)
    assert result.score==expected_score
    assert result.analysis.provenance['llm_used'] is False
