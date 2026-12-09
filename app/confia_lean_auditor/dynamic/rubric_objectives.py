"""DYNAMIC additive-rubric coverage advisory; no grading, rewriting or LLM.

When multiple strategy tags describe complete alternatives, every permitted path
must be able to earn the declared maximum under the additive contract. An
incomplete path is an advisory/approval blocker, not a teacher-score correction.
"""
from decimal import Decimal

from .scoring_paths import diagnose_scoring_paths, field

VERSION = "dynamic-objective-coverage.v1"


def assess_objective_coverage(rubric, review=None):
    """Inspect only criterion metadata; do not classify student work.

    review may be the current generation review or the rubric's recorded review.
    No inference of mathematical equivalence, strategy correctness or scores.
    """
    if review is None:
        generation = field(rubric, "generation")
        review = field(generation, "semantic_review")
    snapshot = dict(
        criteria=field(rubric, "criteria", ()),
        max_score=field(rubric, "max_score", 0),
        generation=dict(semantic_review=review),
    )
    diagnostic = diagnose_scoring_paths(snapshot)
    maximum = Decimal(diagnostic["rubric_max_points"])
    incomplete = {
        path: points for path, points in diagnostic["path_maxima"].items()
        if Decimal(points) < maximum
    }
    # A shared/additive objective may be met by multiple approaches. We flag
    # only truly strategy-specific tags, never a common criterion tagged for
    # every strategy. No heuristic based on the student's phrasing is used.
    distinct = len(diagnostic["path_maxima"]) >= 2
    exclusive = bool(diagnostic["exclusive_criterion_tags"])
    requires_revision = distinct and exclusive and bool(incomplete)
    description = ", ".join(
        f"{key}: {points}/{diagnostic['rubric_max_points']}"
        for key, points in sorted(incomplete.items())
    )
    message = (
        "Trajetórias alternativas não alcançam a nota máxima sob a soma "
        f"aditiva atual ({description}). Reescreva os critérios por objetivos "
        "matemáticos, aceitando métodos equivalentes no mesmo critério; "
        "não some critérios de métodos substitutos. Nenhum peso foi alterado "
        "automaticamente."
        if requires_revision else "Nenhuma insuficiência de trajetória foi encontrada nos metadados; isso não certifica a rubrica."
    )
    return dict(
        version=VERSION,
        requires_revision=requires_revision,
        reviewer_confirmed_conflict=diagnostic["requires_rubric_repair"],
        incomplete_path_maxima=incomplete,
        diagnostic=diagnostic,
        message=message,
    )
