"""Call 130: rubric generation instructions match *unchanged* Pydantic rules.

No HTTP clients, models or tokens are invoked by these offline tests.
"""
import pytest
from pydantic import ValidationError

from confia_lean_auditor.dynamic.models import SuggestedRubric
from confia_lean_auditor.dynamic.provider import PROMPTS


def rubric_case(*, partial='1', dependency_kind='PROCEDURAL', threshold=None):
    return {
        'max_score': '5',
        'warnings': [],
        'criteria': [
            {
                'criterion_id': 'method', 'title': 'Método',
                'description': 'Desenvolver um método matemático válido.',
                'max_points': '2', 'order': 1, 'dependencies': [],
                'credit_levels': [{'level_id': 'intermediate',
                                   'points': partial,
                                   'description': 'Etapa matematicamente válida.'}],
                'dependency_rules': [],
                'notes': '', 'teacher_guidance': '', 'evidence': None,
            },
            {
                'criterion_id': 'result', 'title': 'Resultado',
                'description': 'Concluir o argumento matemático.',
                'max_points': '3', 'order': 2, 'dependencies': ['method'],
                'credit_levels': [],
                'dependency_rules': [{
                    'criterion_id': 'method', 'kind': dependency_kind,
                    'condition': 'Etapa prévia necessária.',
                    'minimum_points': threshold,
                }],
                'notes': '', 'teacher_guidance': '', 'evidence': None,
            },
        ],
    }


def test_guidance_applies_to_teacher_and_formative_rubrics():
    for operation in ('rubric', 'study_rubric'):
        prompt = PROMPTS[operation]
        assert 'STRICTLY LESS' in prompt
        assert 'kind PROCEDURAL or CARRY_FORWARD' in prompt
        assert 'MUST be JSON null' in prompt
        assert 'criteria sum exactly to max_score' in prompt
        assert 'never grade or approve a student here' in prompt


def test_valid_partial_and_procedural_dependency_still_accepted():
    result = SuggestedRubric.model_validate(rubric_case())
    assert result.criteria[0].credit_levels[0].points == 1
    assert result.criteria[1].dependency_rules[0].minimum_points is None


def test_valid_mathematical_threshold_still_accepted():
    result = SuggestedRubric.model_validate(
        rubric_case(dependency_kind='MATHEMATICAL', threshold='1')
    )
    assert result.criteria[1].dependency_rules[0].minimum_points == 1


@pytest.mark.parametrize('partial', ['2', '3'])
def test_full_or_excessive_partial_credit_remains_forbidden(partial):
    with pytest.raises(ValidationError, match='partial levels must be strictly below'):
        SuggestedRubric.model_validate(rubric_case(partial=partial))


@pytest.mark.parametrize('dependency_kind', ['PROCEDURAL', 'CARRY_FORWARD'])
def test_nonmathematical_threshold_remains_forbidden(dependency_kind):
    with pytest.raises(ValidationError, match='only mathematical dependencies'):
        SuggestedRubric.model_validate(
            rubric_case(dependency_kind=dependency_kind, threshold='1')
        )
