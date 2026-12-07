"""Offline unit tests for the experimental draft/adapter, not provider tests.

No production caller uses this contract yet. Arithmetic classification is owned
by the existing parser/checker; these tests exercise structure and conversion.
"""
from copy import deepcopy
from fractions import Fraction
from types import SimpleNamespace
import json
import sys

import pytest
from pydantic import ValidationError

from confia_lean_auditor.dynamic.preparation_draft import (
    ADAPTER_VERSION, DRAFT_VERSION, PreparationDraft, compile_preparation_draft,
)
from confia_lean_auditor.dynamic.preparation_models import PreparationProposal


def sample():
    # A new-contract fixture; NOT the archived output of calls 116 or 117.
    return {
        "mathematical_domain": "Álgebra elementar",
        "normalized_problem": "Resolva 3(x-2)=15 em R e verifique a resposta.",
        "data": ["3(x-2)=15"], "assumptions": [],
        "objects": [{"name": "x", "domain": "R", "constraints": []}],
        "target": "Determinar o conjunto de soluções reais.",
        "expects_unique_result": True,
        "strategies": [{
            "label": "Distributiva", "description": "Expandir e isolar x.",
            "solutions": [{
                "steps": [
                    {"text": "A distributiva fornece a identidade 3(x-2)=3x-6.",
                     "depends_on_steps": [], "mathematical_objects": ["x"],
                     "assertion": {"kind": "IDENTITY", "left": "3*(x-2)",
                                   "right": "3*x-6", "variable": "x"}},
                    {"text": "Sob a equação original, obtém-se 3x-6=15.",
                     "depends_on_steps": [1], "mathematical_objects": ["x"],
                     "assertion": {"kind": "CONDITIONAL_EQUATION", "left": "3*x-6",
                                   "right": "15", "variable": "x",
                                   "assumptions": ["3*(x-2)=15"]}},
                    {"text": "A proposta de conjunto completo é {7}.",
                     "depends_on_steps": [], "mathematical_objects": ["x"],
                     "assertion": {"kind": "ROOT_SET", "left": "3*(x-2)",
                                   "right": "15", "variable": "x", "values": ["7"]}},
                ],
                "final_result": {"kind": "ROOT_SET", "text": "S={7}",
                                 "values": ["7"], "supporting_steps": [3]},
                "key_steps": [1, 2, 3], "uncertainties": [],
            }],
        }], "warnings": [], "uncertainties": [],
    }


def first_solution(data):
    return data["strategies"][0]["solutions"][0]


def compiled(data=None):
    return compile_preparation_draft(PreparationDraft.model_validate(data or sample()))


def test_nested_strategy_produces_valid_internal_references():
    proposal = compiled()
    assert PreparationProposal.model_validate_json(proposal.model_dump_json()) == proposal
    strategy = proposal.alternative_strategies[0]
    solution = proposal.candidate_reference_solutions[0]
    assert solution.strategy_id == strategy.strategy_id == "strategy_01"
    assert strategy.expected_key_claim_ids == tuple(c.claim_id for c in solution.claims)
    assert solution.claims[1].dependencies == (solution.claims[0].claim_id,)
    assert solution.final_result.supporting_claim_ids == (solution.claims[2].claim_id,)


def test_same_draft_yields_same_identifiers_and_does_not_mutate_input():
    data = sample()
    before = deepcopy(data)
    assert compiled(data) == compiled(data)
    assert data == before
    assert DRAFT_VERSION.endswith(".v1") and ADAPTER_VERSION.endswith(".v1")


def test_multiple_strategies_and_solutions_have_unique_global_identifiers():
    data = sample()
    data["strategies"][0]["solutions"].append(deepcopy(first_solution(data)))
    data["strategies"].append(deepcopy(data["strategies"][0]))
    proposal = compiled(data)
    solutions = proposal.candidate_reference_solutions
    claims = [c.claim_id for s in solutions for c in s.claims]
    assert len(solutions) == 4 and len(set(claims)) == 12
    assert len({s.solution_id for s in solutions}) == 4


def test_labels_need_not_be_identifiers_and_are_not_used_to_match_references():
    data = sample()
    data["strategies"][0]["label"] = "Divisão por 3 / distributiva — método A"
    proposal = compiled(data)
    assert proposal.candidate_reference_solutions[0].strategy_id == "strategy_01"
    assert proposal.candidate_reference_solutions[0].strategy_label == data["strategies"][0]["label"]


def test_order_does_not_invent_mathematical_dependencies():
    claims = compiled().candidate_reference_solutions[0].claims
    assert claims[0].dependencies == ()
    assert claims[2].dependencies == ()


@pytest.mark.parametrize("bad", [[0], [-1], [True], ["1"], [1.0], [2], [3], [1, 1]])
def test_invalid_dependency_rejected(bad):
    data = sample()
    first_solution(data)["steps"][1]["depends_on_steps"] = bad
    with pytest.raises(ValidationError):
        PreparationDraft.model_validate(data)


@pytest.mark.parametrize("field", ["key_steps", "supporting_steps"])
@pytest.mark.parametrize("bad", [[4], [1, 1], [0], [False]])
def test_bad_key_or_final_reference_rejected(field, bad):
    data = sample()
    solution = first_solution(data)
    target = solution["final_result"] if field == "supporting_steps" else solution
    target[field] = bad
    with pytest.raises(ValidationError):
        PreparationDraft.model_validate(data)


def test_conditional_equation_is_explicitly_unverified_and_preserves_assumptions():
    claim = compiled().candidate_reference_solutions[0].claims[1]
    assert claim.check.kind == "NONE"
    assert claim.check.left == claim.check.right == claim.check.variable == ""
    assert claim.check.values == ()
    assert claim.claim_type == "CONDITIONAL_EQUATION"
    assert claim.proposed_verifier == "SEMANTIC_RESIDUAL"
    assert "3*(x-2)=15" in claim.normalized_form
    assert "3*x-6 = 15" in claim.normalized_form
    assert claim.dependencies == ("s01_c01_step_01",)


@pytest.mark.parametrize("left,right", [("3*x-6", "15"), ("3*x", "21"), ("x", "7")])
def test_false_identity_is_preserved_for_existing_checker_not_repaired(left, right):
    data = sample()
    assertion = first_solution(data)["steps"][0]["assertion"]
    assertion.update(left=left, right=right)
    claim = compiled(data).candidate_reference_solutions[0].claims[0]
    assert claim.check.kind == "EQUALITY"
    assert (claim.check.left, claim.check.right) == (left, right)
    assert claim.claim_type == "IDENTITY"
    # Mathematical contradiction must still be determined by the existing checker.


def test_hypotheses_cannot_be_attached_to_an_identity():
    data = sample()
    first_solution(data)["steps"][0]["assertion"]["assumptions"] = ["x=7"]
    with pytest.raises(ValidationError):
        PreparationDraft.model_validate(data)


def test_conditional_equation_requires_explicit_assumptions():
    data = sample()
    first_solution(data)["steps"][1]["assertion"]["assumptions"] = []
    with pytest.raises(ValidationError):
        PreparationDraft.model_validate(data)


def test_root_set_is_proposed_not_corrected_or_bound_by_adapter():
    data = sample()
    first_solution(data)["steps"][2]["assertion"].update(left="x^2", right="4", values=["2"])
    proposal = compiled(data)
    check = proposal.candidate_reference_solutions[0].claims[2].check
    assert (check.left, check.right, check.values) == ("x^2", "4", ("2",))
    assert proposal.normalized_problem == data["normalized_problem"]
    assert not hasattr(proposal, "trust_state")
    # Incomplete roots/source mismatch are not silently changed into a valid result.


@pytest.mark.parametrize("left,right", [("15", "15"), ("12", "18")])
def test_numeric_assertion_uses_existing_parser_and_keeps_both_values(monkeypatch, left, right):
    # Unit boundary mock, not a substitute for the canonical parser regressions.
    seen = []
    def parsed(text):
        seen.append(text)
        return Fraction(text)
    monkeypatch.setitem(sys.modules,
        "confia_lean_auditor.core.math_canonical.rational",
        SimpleNamespace(rational_value=parsed))
    data = sample()
    first_solution(data)["steps"][0]["assertion"] = {
        "kind": "SUBSTITUTION", "left": left, "right": right,
    }
    check = compiled(data).candidate_reference_solutions[0].claims[0].check
    assert seen == [left, right]
    assert (check.kind, check.variable, check.values) == ("EQUALITY", "", ())
    assert (check.left, check.right) == (left, right)


def test_nonnumeric_substitution_rejected_by_adapter(monkeypatch):
    monkeypatch.setitem(sys.modules,
        "confia_lean_auditor.core.math_canonical.rational",
        SimpleNamespace(rational_value=lambda _text: None))
    data = sample()
    first_solution(data)["steps"][0]["assertion"] = {
        "kind": "SUBSTITUTION", "left": "x", "right": "7",
    }
    with pytest.raises(ValueError, match="SUBSTITUTION"):
        compiled(data)


def test_unverified_step_keeps_limitation_and_no_check():
    data = sample()
    first_solution(data)["steps"][0]["assertion"] = {
        "kind": "UNVERIFIED", "limitation": "Argumento geométrico fora deste contrato.",
    }
    claim = compiled(data).candidate_reference_solutions[0].claims[0]
    assert claim.check.kind == "NONE"
    assert claim.proposed_verifier == "REVIEW_ONLY"
    assert claim.verifier_reason == "Argumento geométrico fora deste contrato."


def test_empty_candidates_and_uncertainties_are_preserved():
    data = sample()
    data["strategies"] = []
    data["uncertainties"] = ["Domínio não especificado."]
    data["warnings"] = [{"code": "DOMAIN", "message": "Confira o domínio.", "requires_review": True}]
    proposal = compiled(data)
    assert proposal.candidate_reference_solutions == proposal.alternative_strategies == ()
    assert proposal.uncertainties == ("Domínio não especificado.",)
    assert proposal.warnings[0].requires_review


def test_more_than_five_total_solutions_is_rejected():
    data = sample()
    data["strategies"] *= 6
    with pytest.raises(ValidationError, match="at most five"):
        PreparationDraft.model_validate(data)


def test_legacy_missing_strategy_still_rejected():
    legacy = compiled().model_dump(mode="json")
    legacy["candidate_reference_solutions"][0]["strategy_id"] = "estrategia_ausente"
    with pytest.raises(ValidationError, match="missing strategy"):
        PreparationProposal.model_validate(legacy)
    with pytest.raises(ValidationError):
        PreparationDraft.model_validate(legacy)


def test_legacy_proposal_is_not_silently_converted():
    legacy = compiled()
    with pytest.raises(TypeError, match="legacy responses"):
        compile_preparation_draft(legacy)


def test_bypassed_validation_is_revalidated_by_compiler():
    original = PreparationDraft.model_validate(sample())
    strategy = original.strategies[0]
    solution = strategy.solutions[0].model_copy(update={"key_steps": (40,)})
    bypass = original.model_copy(update={"strategies": (strategy.model_copy(update={"solutions": (solution,)}),)})
    with pytest.raises(ValidationError):
        compile_preparation_draft(bypass)


def test_extra_model_supplied_global_ids_rejected():
    data = sample()
    data["strategies"][0]["strategy_id"] = "model_owned_id"
    with pytest.raises(ValidationError):
        PreparationDraft.model_validate(data)


def test_schema_is_serializable_and_contains_no_global_reference_fields():
    schema = json.dumps(PreparationDraft.model_json_schema())
    assert '"strategy_id"' not in schema
    assert '"claim_id"' not in schema
    assert '"solution_id"' not in schema
    assert '"CONDITIONAL_EQUATION"' in schema
    assert '"ROOT_SET"' in schema
    assert '"IDENTITY"' in schema


def test_compiler_does_not_claim_formal_verification():
    proposal = compiled()
    assert all(not c.formalizability_candidate for s in proposal.candidate_reference_solutions for c in s.claims)
    assert not hasattr(proposal, "formal_status")
    assert not hasattr(proposal, "automatic_correction_allowed")
