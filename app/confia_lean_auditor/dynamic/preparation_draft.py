"""Experimental preparation input; pure adapter, NOT wired to the provider.

The model supplies nested strategies and local step references, not global IDs.
Declared identities remain identities (including false ones); conditional steps
are represented explicitly and carry no exact-verification claim. Compiling a
proposal does not verify its mathematics, source binding or pedagogical validity.
"""
from __future__ import annotations

from typing import Annotated, Literal, Union

from pydantic import Field, model_validator

from .preparation_models import (
    AlternativeStrategy, Assumption, CandidateSolution, CheckSpec, Evidence,
    FinalResult, MathematicalObject, PreparationProposal, ReferenceClaim, Warning,
)

DRAFT_VERSION = "dynamic-preparation-draft.v1"
ADAPTER_VERSION = "dynamic-preparation-draft-adapter.v1"

Text = Annotated[str, Field(min_length=1, max_length=3000)]
Expression = Annotated[str, Field(min_length=1, max_length=2048)]
Variable = Annotated[str, Field(min_length=1, max_length=20)]
StepNumber = Annotated[int, Field(strict=True, ge=1, le=40)]


class IdentityDraft(Evidence):
    """An asserted unconditional identity; the existing checker may refute it."""
    kind: Literal["IDENTITY"]
    left: Expression
    right: Expression
    variable: str = Field(max_length=20)


class SubstitutionDraft(Evidence):
    """A declared numeric check, not a proof of uniqueness or source binding."""
    kind: Literal["SUBSTITUTION"]
    left: Expression
    right: Expression


class ConditionalEquationDraft(Evidence):
    """An equation under stated assumptions, not an unconditional identity."""
    kind: Literal["CONDITIONAL_EQUATION"]
    left: Expression
    right: Expression
    variable: Variable
    assumptions: tuple[Text, ...] = Field(min_length=1, max_length=20)


class RootSetDraft(Evidence):
    """A proposed complete root set of the explicitly declared equation."""
    kind: Literal["ROOT_SET"]
    left: Expression
    right: Expression
    variable: Variable
    values: tuple[Expression, ...] = Field(min_length=1, max_length=20)


class UnverifiedDraft(Evidence):
    kind: Literal["UNVERIFIED"]
    limitation: Text


# Plain tagged alternatives. No provider-specific schema is activated here.
AssertionDraft = Union[
    IdentityDraft, SubstitutionDraft, ConditionalEquationDraft,
    RootSetDraft, UnverifiedDraft,
]


class StepDraft(Evidence):
    text: Text
    depends_on_steps: tuple[StepNumber, ...] = Field(max_length=40)
    mathematical_objects: tuple[Variable, ...] = Field(max_length=40)
    assertion: AssertionDraft


class FinalDraft(Evidence):
    kind: Literal[
        "ROOT_SET", "EXPRESSION", "TEXT", "NO_SOLUTION", "NON_UNIQUE", "UNKNOWN"
    ]
    text: Text
    values: tuple[Expression, ...] = Field(max_length=20)
    supporting_steps: tuple[StepNumber, ...] = Field(max_length=40)


def _distinct_in_range(numbers: tuple[int, ...], upper: int, name: str) -> None:
    if len(set(numbers)) != len(numbers) or any(n > upper for n in numbers):
        raise ValueError(f"{name}: repeated or nonexistent local step")


class SolutionDraft(Evidence):
    steps: tuple[StepDraft, ...] = Field(max_length=40)
    final_result: FinalDraft
    key_steps: tuple[StepNumber, ...] = Field(max_length=40)
    uncertainties: tuple[Text, ...] = Field(max_length=40)

    @model_validator(mode="after")
    def references(self) -> SolutionDraft:
        for number, step in enumerate(self.steps, 1):
            _distinct_in_range(step.depends_on_steps, number - 1, "dependency")
        _distinct_in_range(self.key_steps, len(self.steps), "key_steps")
        _distinct_in_range(
            self.final_result.supporting_steps, len(self.steps), "final_result"
        )
        return self


class StrategyDraft(Evidence):
    label: Text
    description: Text
    solutions: tuple[SolutionDraft, ...] = Field(min_length=1, max_length=5)


class PreparationDraft(Evidence):
    """New-input contract only; legacy proposals are never repaired by parsing."""
    mathematical_domain: Text
    normalized_problem: str = Field(min_length=1, max_length=20000)
    data: tuple[Text, ...] = Field(max_length=80)
    assumptions: tuple[Assumption, ...] = Field(max_length=40)
    objects: tuple[MathematicalObject, ...] = Field(max_length=40)
    target: Text
    expects_unique_result: bool
    strategies: tuple[StrategyDraft, ...] = Field(max_length=10)
    warnings: tuple[Warning, ...] = Field(max_length=40)
    uncertainties: tuple[Text, ...] = Field(max_length=40)

    @model_validator(mode="after")
    def bounded_solutions(self) -> PreparationDraft:
        if sum(len(strategy.solutions) for strategy in self.strategies) > 5:
            raise ValueError("at most five candidate solutions in the proposal")
        return self


def _check(assertion: AssertionDraft) -> tuple[CheckSpec, str, str, str]:
    """Return check, capability, reason and preserved mathematical statement."""
    if isinstance(assertion, IdentityDraft):
        return (
            CheckSpec(kind="EQUALITY", left=assertion.left, right=assertion.right,
                      variable=assertion.variable, values=()),
            "SYMBOLIC_ALGEBRA", "Identidade proposta; verificar sem hipóteses.",
            f"{assertion.left} = {assertion.right}",
        )
    if isinstance(assertion, SubstitutionDraft):
        # Use the existing restricted parser, never eval or generated code.
        from confia_lean_auditor.core.math_canonical.rational import rational_value
        if any(rational_value(v) is None for v in (assertion.left, assertion.right)):
            raise ValueError("SUBSTITUTION requires supported numeric expressions")
        return (
            CheckSpec(kind="EQUALITY", left=assertion.left, right=assertion.right,
                      variable="", values=()),
            "EXACT_ARITHMETIC", "Igualdade numérica; não comprova unicidade.",
            f"{assertion.left} = {assertion.right}",
        )
    if isinstance(assertion, RootSetDraft):
        return (
            CheckSpec(kind="ROOT_SET", left=assertion.left, right=assertion.right,
                      variable=assertion.variable, values=assertion.values),
            "DETERMINISTIC", "Raízes declaradas; completude e vínculo exigem análise.",
            f"{assertion.left} = {assertion.right}; roots={assertion.values!r}",
        )
    none = CheckSpec(kind="NONE", left="", right="", variable="", values=())
    if isinstance(assertion, ConditionalEquationDraft):
        return (
            none, "SEMANTIC_RESIDUAL",
            "Equação sob hipóteses; nenhuma implicação foi verificada.",
            f"Hipóteses: {'; '.join(assertion.assumptions)}. "
            f"Equação condicional: {assertion.left} = {assertion.right}",
        )
    return none, "REVIEW_ONLY", assertion.limitation, assertion.limitation


def compile_preparation_draft(draft: PreparationDraft) -> PreparationProposal:
    """Construct references only. Never solve, approve, persist or call an API.

    IDs are deterministic for the same ordered draft; they are not stable across
    reordered or edited drafts. Dependencies are explicit, not inferred from order.
    """
    if not isinstance(draft, PreparationDraft):
        raise TypeError("expected PreparationDraft; legacy responses are not repaired")
    # Revalidate even instances created with model_construct/model_copy(update=...).
    draft = PreparationDraft.model_validate(draft.model_dump(mode="json"))
    solutions, strategies = [], []
    for strategy_number, strategy in enumerate(draft.strategies, 1):
        strategy_id = f"strategy_{strategy_number:02d}"
        expected = []
        for solution_number, solution in enumerate(strategy.solutions, 1):
            prefix = f"s{strategy_number:02d}_c{solution_number:02d}"
            ids = {i: f"{prefix}_step_{i:02d}" for i in range(1, len(solution.steps)+1)}
            claims = []
            for i, step in enumerate(solution.steps, 1):
                check, capability, reason, normalized = _check(step.assertion)
                claims.append(ReferenceClaim(
                    claim_id=ids[i], text=step.text, normalized_form=normalized,
                    claim_type=step.assertion.kind,
                    dependencies=tuple(ids[j] for j in step.depends_on_steps),
                    mathematical_objects=step.mathematical_objects,
                    proposed_verifier=capability, verifier_reason=reason,
                    formalizability_candidate=False, check=check,
                ))
            final = solution.final_result
            solutions.append(CandidateSolution(
                solution_id=f"{prefix}_solution", strategy_id=strategy_id,
                strategy_label=strategy.label, claims=tuple(claims),
                final_result=FinalResult(
                    kind=final.kind, text=final.text, values=final.values,
                    supporting_claim_ids=tuple(ids[j] for j in final.supporting_steps),
                ),
                uncertainties=solution.uncertainties,
            ))
            expected.extend(ids[j] for j in solution.key_steps)
        strategies.append(AlternativeStrategy(
            strategy_id=strategy_id, description=strategy.description,
            expected_key_claim_ids=tuple(expected),
        ))
    return PreparationProposal(
        mathematical_domain=draft.mathematical_domain,
        normalized_problem=draft.normalized_problem, data=draft.data,
        assumptions=draft.assumptions, objects=draft.objects, target=draft.target,
        expects_unique_result=draft.expects_unique_result,
        candidate_reference_solutions=tuple(solutions),
        alternative_strategies=tuple(strategies), warnings=draft.warnings,
        uncertainties=draft.uncertainties,
    )
