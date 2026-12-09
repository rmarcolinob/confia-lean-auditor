"""Conservative, metadata-only audit for ambiguous DYNAMIC scoring paths.

This is not a mathematical proof, a strategy classifier, or a grading engine.
It detects already-reviewed additive/exclusive-path inconsistencies and refuses
automatic consolidation. It never repairs an approved rubric or rewrites history.
"""
from decimal import Decimal

SCHEMA_VERSION = "dynamic-scoring-paths-diagnostic.v1"
RISK = "UNRESOLVED_ALTERNATIVE_SCORING_PATHS"


def field(obj, key, default=None):
    return obj.get(key, default) if isinstance(obj, dict) else getattr(obj, key, default)


def diagnose_scoring_paths(rubric):
    """Assess *rubric metadata*, never infer a method from the student's text.

    A reviewer alert plus at least two distinct strategy-tagged groups is needed
    before blocking scoring. Merely listing two acceptable ways to prove a single
    criterion is not by itself a scoring-path conflict.
    """
    criteria = list(field(rubric, "criteria", ()) or ())
    generation = field(rubric, "generation")
    review = field(generation, "semantic_review")
    overlap = bool(field(review, "overlap_detected", False))
    alternate_warning = bool(field(review, "unjustified_single_strategy", False))
    tagged = []
    vocabulary = set()
    for criterion in criteria:
        evidence = field(criterion, "evidence")
        raw_tags = field(evidence, "accepted_alternative_strategies", ()) or ()
        tags = frozenset(tag for tag in raw_tags if isinstance(tag, str) and tag.strip())
        tagged.append((str(field(criterion, "criterion_id")),
                       Decimal(str(field(criterion, "max_points"))), tags))
        vocabulary.update(tags)
    paths = tuple(sorted(vocabulary))
    caps = {path: sum((points for _cid, points, tags in tagged
                       if not tags or path in tags), Decimal(0)) for path in paths}
    exclusive = {cid: sorted(tags) for cid, _points, tags in tagged
                 if tags and set(tags) != vocabulary}
    has_conflict = len(paths) >= 2 and bool(exclusive) and (overlap or alternate_warning)
    maximum = Decimal(str(field(rubric, "max_score", 0)))
    return dict(
        schema_version=SCHEMA_VERSION,
        status=RISK if has_conflict else "NO_CONFIRMED_PATH_CONFLICT",
        requires_rubric_repair=has_conflict,
        rubric_max_points=str(maximum),
        path_maxima={name: str(caps[name]) for name in paths},
        exclusive_criterion_tags=exclusive,
        reviewed_overlap=overlap,
        reviewed_unjustified_alternative=alternate_warning,
        scope="Only approved rubric tags and existing reviewer flags; not a proof or a student strategy judgment.",
    )


def explain_scoring_path_diagnostic(diagnostic):
    if not diagnostic["requires_rubric_repair"]:
        return "Nenhuma incompatibilidade de trajetórias confirmada por este diagnóstico; não certifica a rubrica."
    paths = ", ".join(
        f"{name}: {points}/{diagnostic['rubric_max_points']}"
        for name, points in diagnostic["path_maxima"].items()
    )
    return ("Rubrica com trajetórias alternativas sobrepostas e sem regra de exclusividade "
            f"executável ({paths}). O total dos critérios não representa uma nota "
            "justa para cada método. Corrija a rubrica e aprove nova versão; "
            "nenhuma nota reconciliada pode ser inferida automaticamente.")


def guard_reconciliation_rows(rows, rubric):
    """Fail closed for *new* reconciliations; never modify an existing record.

    The grader's point breakdown stays visible as historical/provisional evidence,
    but a new reconciliation cannot turn double counted routes into a final score.
    The caller's model contract ensures REVIEW_REQUIRED => total=None in DYNAMIC.
    """
    diagnostic = diagnose_scoring_paths(rubric)
    if not diagnostic["requires_rubric_repair"]:
        return rows
    reason = explain_scoring_path_diagnostic(diagnostic)
    guarded = []
    for row in rows:
        original_points = field(row, "grader_points")
        technical = bool(field(row, "technical_uncertainty", False))
        updated = dict(
            status="TECHNICAL_ERROR" if technical else "REVIEW_REQUIRED",
            automation="REVIEW_ONLY", review_required=True,
            reconciled_points=original_points,
            recovered_credit=Decimal(0), points_removed=Decimal(0),
            reason=str(field(row, "reason", "")).rstrip() + " " + reason,
        )
        # Model copies are not validated by Pydantic; the caller revalidates
        # the full reconciliation, and tests cover delta/automation invariants.
        guarded.append(row.model_copy(update=updated))
    return guarded


def stop_before_semantic_grading(result, rubric):
    """Prevent paid criterion calls on an already flagged, inconsistent rubric.

    Returns None for normal rubrics. For an unsafe rubric, returns a validated
    *indeterminate* DynamicAuditResult. The accepted source and its existing
    deterministic evidence remain in the immutable audit run.
    """
    diagnostic = diagnose_scoring_paths(rubric)
    if not diagnostic["requires_rubric_repair"]:
        return None
    from .grading_models import DynamicAuditResult

    reason = explain_scoring_path_diagnostic(diagnostic)
    decisions = []
    for decision in result.decisions:
        # This is a local policy abstention, not an LLM response or an inference.
        trace = dict(decision="review", gate_reason=RISK,
                     formal_certification=False,
                     execution=dict(stage="grader", adapter="scoring_path_guard",
                                    adapter_called=False, response_received=False,
                                    llm_used=False, state="blocked_before_provider"))
        decisions.append(decision.model_copy(update=dict(
            suggested_points=Decimal(0), automation="REVIEW_ONLY",
            sufficiency="INSUFFICIENT", review_required=True,
            semantic_trace=trace, explanation=reason,
            warnings=[*decision.warnings, reason],
        )))
    analysis = result.analysis.model_copy(update=dict(
        warnings=[*result.analysis.warnings, reason],
        provenance={**result.analysis.provenance,
                    "scoring_path_diagnostic": diagnostic,
                    "semantic_evaluation_attempted": False},
    ))
    items = [dict(id=d.criterion_id, description=d.description,
                  points=None, max_points=float(d.max_points),
                  verification_status="review_only",
                  verification_level="NOT_FORMALLY_VERIFIED",
                  evidence=d.evidence, assessment_note=reason)
             for d in decisions]
    changed = result.model_copy(update=dict(
        decisions=decisions, analysis=analysis, score=None, suggested_score=None,
        review_required=True, verdict="inconclusivo",
        uncertainty=[*result.uncertainty, reason],
        reviewed_components=[],
        unreviewed_components=[d.criterion_id for d in decisions],
        rubric_assessment=dict(assessment_status="partial", items=items),
        feedback=reason,
    ))
    # model_copy does not validate, so force all original grading invariants.
    return DynamicAuditResult.model_validate(changed.model_dump(mode="json"))
