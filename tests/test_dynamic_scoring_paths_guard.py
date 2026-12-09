"""Offline regression for the DYNAMIC alternative-path guard (no API or storage)."""
from copy import deepcopy
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace

import pytest
from confia_lean_auditor.dynamic.scoring_paths import (
    SCHEMA_VERSION, RISK, diagnose_scoring_paths,
    explain_scoring_path_diagnostic, guard_reconciliation_rows,
)
from confia_lean_auditor.dynamic.reconciliation_models import CriterionReconciliation


def rubric():
    # Nonpersonal reproduction of the four-criterion conflict observed in LIVE.
    def crit(cid, value, paths):
        return dict(criterion_id=cid, max_points=value, evidence=dict(
            accepted_alternative_strategies=paths))
    return dict(max_score="10", criteria=[
        crit("1", "2", ["factorization_strategy"]),
        crit("2", "3", ["factorization_strategy"]),
        crit("3", "4", ["modular_strategy"]),
        crit("4", "1", ["factorization_strategy", "modular_strategy"]),
    ], generation=dict(semantic_review=dict(
        overlap_detected=True, unjustified_single_strategy=True)))


def row(cid="1", *, grader="2", reconciled="2", technical=False):
    delta = Decimal(reconciled) - Decimal(grader)
    mode = "AUTO_ADJUST_UP" if delta > 0 else "AUTO_ADJUST_DOWN" if delta < 0 else "AUTO_ACCEPT"
    return CriterionReconciliation(
        criterion_id=cid, max_points=Decimal("4"), grader_points=Decimal(grader),
        reviewer_points=Decimal(reconciled), grader_evidence=[], reviewer_evidence=[],
        mathematical_verification=[], fidelity_binding_state="SEMANTIC_NOT_FORMAL",
        sufficiency="COMPLETE", status="TECHNICAL_ERROR" if technical else "AGREEMENT_SUPPORTED",
        reconciled_points=Decimal(reconciled), automation=mode, reason="Evidências analisadas.",
        review_required=False, technical_uncertainty=technical,
        recovered_credit=max(delta, Decimal(0)), points_removed=max(-delta, Decimal(0)))


def test_exact_live_rubric_structure_reproduces_path_caps():
    report = diagnose_scoring_paths(rubric())
    assert report["schema_version"] == SCHEMA_VERSION
    assert report["status"] == RISK
    assert report["requires_rubric_repair"] is True
    assert report["path_maxima"] == {"factorization_strategy":"6", "modular_strategy":"5"}
    assert report["rubric_max_points"] == "10"
    assert "Corrija a rubrica" in explain_scoring_path_diagnostic(report)


def test_removing_only_the_review_alert_does_not_invent_authority():
    r = rubric()
    r["generation"]["semantic_review"] = dict(overlap_detected=False, unjustified_single_strategy=False)
    report = diagnose_scoring_paths(r)
    assert not report["requires_rubric_repair"]
    assert report["path_maxima"]["factorization_strategy"] == "6"
    assert "não certifica" in explain_scoring_path_diagnostic(report)


def test_single_method_and_shared_criteria_are_not_blocked():
    r = rubric()
    for criterion in r["criteria"]:
        criterion["evidence"]["accepted_alternative_strategies"] = ["factorization_strategy"]
    assert not diagnose_scoring_paths(r)["requires_rubric_repair"]


def test_multistrategy_on_all_criteria_is_not_exclusive():
    r = rubric()
    for criterion in r["criteria"]:
        criterion["evidence"]["accepted_alternative_strategies"] = ["factorization_strategy","modular_strategy"]
    assert not diagnose_scoring_paths(r)["requires_rubric_repair"]


def test_missing_generation_is_not_assumed_to_have_reviewer_alert():
    r = rubric()
    r["generation"] = None
    assert not diagnose_scoring_paths(r)["requires_rubric_repair"]


def test_reconciliation_cannot_complete_by_agreement_on_invalid_paths():
    original = row()
    guarded = guard_reconciliation_rows([original], rubric())
    assert original.status == "AGREEMENT_SUPPORTED" # Immutable prior row.
    assert guarded[0].status == "REVIEW_REQUIRED"
    assert guarded[0].automation == "REVIEW_ONLY"
    assert guarded[0].review_required
    assert guarded[0].reconciled_points == original.grader_points
    assert "alternativas" in guarded[0].reason
    CriterionReconciliation.model_validate(guarded[0].model_dump(mode="json"))


@pytest.mark.parametrize("before,after", [("2","3"),("3","1")])
def test_adjusted_reconciliation_is_reset_to_provisional_before_abstention(before,after):
    original = row(grader=before,reconciled=after)
    guarded, = guard_reconciliation_rows([original], rubric())
    assert guarded.reconciled_points == original.grader_points
    assert guarded.recovered_credit == guarded.points_removed == Decimal(0)
    CriterionReconciliation.model_validate(guarded.model_dump(mode="json"))


def test_technical_error_remains_technical_when_paths_are_invalid():
    original = row(technical=True)
    guarded, = guard_reconciliation_rows([original], rubric())
    assert guarded.status == "TECHNICAL_ERROR"
    assert guarded.technical_uncertainty
    assert guarded.review_required


def test_zero_is_genuine_provisional_zero_not_missing_or_new_credit():
    original = row(grader="0", reconciled="0")
    guarded, = guard_reconciliation_rows([original], rubric())
    assert guarded.reconciled_points == Decimal(0)
    assert guarded.status == "REVIEW_REQUIRED"


def test_valid_rubric_retains_original_rows_exactly():
    r = rubric()
    r["generation"] = None
    original = row()
    guarded = guard_reconciliation_rows([original], r)
    assert guarded[0] is original


def test_guard_wiring_is_confined_to_dynamic_semantic_and_review_service():
    import confia_lean_auditor.dynamic.semantic as sem
    import confia_lean_auditor.dynamic.review_service as rv
    import inspect
    assert "stop_before_semantic_grading" in inspect.getsource(sem.augment)
    assert "guard_reconciliation_rows" in inspect.getsource(sem.reconcile)
    assert "diagnose_scoring_paths" in inspect.getsource(rv.DynamicReviewService.execute)
