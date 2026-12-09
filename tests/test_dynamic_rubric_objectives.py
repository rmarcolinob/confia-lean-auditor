"""Generation-side DYNAMIC objective rubric rules. All tests offline."""
from copy import deepcopy
from types import SimpleNamespace

import pytest

from confia_lean_auditor.dynamic.rubric_objectives import (
    VERSION, assess_objective_coverage,
)
from confia_lean_auditor.dynamic.provider import PROMPTS, RUBRIC_OBJECTIVES_PROMPT_VERSION
from confia_lean_auditor.dynamic.models import RubricContent
from confia_lean_auditor.dynamic.store import DynamicConflict
from test_dynamic_dy2 import ControlledProvider, approve, prepare, suggest, suggestion, ACTOR, store


def buggy_rubric():
    data = suggestion()
    # Same additive defect: different methods receive different criteria.
    data['criteria'][0]['evidence']['accepted_alternative_strategies'] = ['factor']
    data['criteria'][1]['evidence']['accepted_alternative_strategies'] = ['factor']
    data['criteria'][2]['evidence']['accepted_alternative_strategies'] = ['formula']
    return data


def flagged_review():
    return dict(warnings=[], overlap_detected=True, vague_criteria=False,
        impossible_dependency=False, absent_information_required=False,
        unjustified_single_strategy=True,
        rationale='Trajetórias mutuamente substitutas foram somadas.')


def test_objective_prompt_is_common_for_teacher_and_study():
    for operation in ('rubric', 'study_rubric'):
        p = PROMPTS[operation]
        assert 'OBJECTIVE-COVERAGE' in p
        assert 'Do not score alternative methods as separate additive criteria' in p
        assert 'max_score' in p
    assert RUBRIC_OBJECTIVES_PROMPT_VERSION == 'objectives-v1'
    assert 'OBJECTIVE-COVERAGE' in PROMPTS['review_rubric']


def test_inconsistent_alternative_caps_are_diagnosed_without_teacher_scores():
    rubric = buggy_rubric()
    report = assess_objective_coverage(rubric, flagged_review())
    assert report['version'] == VERSION
    assert report['requires_revision']
    assert report['reviewer_confirmed_conflict']
    assert report['incomplete_path_maxima'] == {'factor': '6', 'formula': '4'}
    assert 'não some critérios' in report['message']


def test_no_reviewer_flag_still_reports_structural_undercoverage():
    report = assess_objective_coverage(buggy_rubric(), dict(overlap_detected=False,
        unjustified_single_strategy=False))
    assert report['requires_revision']
    assert not report['reviewer_confirmed_conflict']


def test_valid_method_neutral_4_4_2_can_award_complete_solution():
    options = []
    for index, (name, points) in enumerate((('Divisibilidade por 2', '4'),
                                             ('Divisibilidade por 3', '4'),
                                             ('Conclusao por 6', '2')), 1):
        options.append(dict(criterion_id=str(index), title=name, description=name,
            max_points=points, order=index, dependencies=[], notes='',
            teacher_guidance='', evidence=dict(mathematical_objective=name,
            related_reference_claims=[],
            accepted_alternative_strategies=['factor', 'formula'],
            verifier_hints=[], warnings=[])))
    rubric = RubricContent.model_validate(dict(max_score='10', criteria=options))
    assert sum(c.max_points for c in rubric.criteria) == rubric.max_score
    assert not assess_objective_coverage(rubric)['requires_revision']


def test_ai_suggestion_persists_repair_warning_and_approval_refuses(store):
    doc = prepare(store)
    p = ControlledProvider(rubric=buggy_rubric(), review=flagged_review())
    doc = suggest(store, doc, p)
    codes = {w['code'] for w in doc['rubrics'][-1]['review_warnings']}
    assert 'ALTERNATIVE_PATH_COVERAGE' in codes
    assert not doc['approvals']
    with pytest.raises(DynamicConflict, match='Trajetórias alternativas'):
        approve(store, doc, True)
    assert not store.get(doc['problem']['problem_id'], ACTOR)['approvals']


def test_teacher_rewrites_to_common_objectives_and_can_approve(store):
    from confia_lean_auditor.dynamic.models import SaveRubric
    from test_dynamic_dy2 import ACTOR
    doc = suggest(store, prepare(store), ControlledProvider(
        rubric=buggy_rubric(), review=flagged_review()))
    draft_id = doc['rubrics'][-1]['rubric_id']
    # A teacher repairs strategy coverage and acknowledges original warnings;
    # no existing draft, event, source or published score is rewritten.
    criteria = deepcopy(doc['rubrics'][-1]['criteria'])
    for criterion in criteria:
        criterion['evidence']['accepted_alternative_strategies'] = ['factor', 'formula']
    doc = store.save_rubric(doc['problem']['problem_id'], SaveRubric(
        expected_revision=doc['revision'], statement_version=1,
        max_score='10', criteria=criteria), ACTOR, base_id=draft_id)
    assert not assess_objective_coverage(doc['rubrics'][-1])['requires_revision']
    doc = approve(store, doc, True)
    assert doc['rubrics'][-1]['status'] == 'APPROVED'
    assert doc['rubrics'][0]['rubric_id'] == draft_id


def test_teacher_only_rubric_remains_under_existing_approval_contract(store):
    from test_dynamic_dy1 import create, save, approve as teacher_approve
    doc = save(store, create(store))
    assert doc['rubrics'][-1]['generation'] is None
    result = teacher_approve(store, doc)
    assert result['rubrics'][-1]['status'] == 'APPROVED'
