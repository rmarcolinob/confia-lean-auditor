"""Semantic B: a literal item label is not an invalid or cross-item quote.

These tests never make paid calls. The PautaEngine remains the only scorer;
true provider errors and unauthorized positive claims stay inconclusive.
"""
from confia_lean_auditor.semantic_policy.tme_context import partition_quotes
from confia_lean_auditor.semantic_policy.tme import apply
from confia_lean_auditor.tme.registry import audit_tme
from confia_lean_auditor.tme.accepted_audit import pauta_for


def binding(solution, item, value):
    start = solution.index(value, solution.index(f"[{item}]"))
    return dict(item_id=item, source_text=value,
                occurrences=[dict(start=start, end=start + len(value))],
                evidence_id="test:" + item)


def quote(value):
    return dict(text=value, occurrences=[])


def test_literal_same_line_header_is_within_its_item_not_an_error():
    solution = "[a] 137\n\n[b] 20\n\n[c] 10\n\n[d] 34"
    valid, invalid = partition_quotes(
        dict(quotes=[quote("[b] 20")]),
        [binding(solution, "b", "20")], solution)
    assert [q["text"] for q in valid] == ["[b] 20"]
    assert invalid == []


def test_literal_standalone_header_is_within_its_item():
    solution = "[a]\n137\n[b]\n20"
    allowed, rejected = partition_quotes(
        dict(quotes=[quote("[b]\n20")]),
        [binding(solution, "b", "20")], solution)
    assert len(allowed) == 1 and not rejected


def test_cross_item_quotes_are_not_authorized_by_global_solution():
    solution = "[a] 137\n[b] 20"
    allowed, rejected = partition_quotes(
        dict(quotes=[quote("[b] 20"), quote("[a] 137")]),
        [binding(solution, "b", "20")], solution)
    assert [q["text"] for q in allowed] == ["[b] 20"]
    assert [q["text"] for q in rejected] == ["[a] 137"]


def test_quote_cannot_cross_item_boundary():
    solution = "[a] 137\n[b] 20"
    allowed, rejected = partition_quotes(
        dict(quotes=[quote("[a] 137\n[b] 20")]),
        [binding(solution, "b", "20")], solution)
    assert not allowed and len(rejected) == 1


def test_full_p1_wrong_numeric_answers_are_scored_without_inventing_steps():
    items = dict(a="137", b="20", c="10", d="34")
    solution = "\n\n".join(f"[{item}] {value}" for item, value in items.items())
    bridge, baseline = audit_tme(
        "TME2026P1", items, solution_id="semantic-quote-scope-p1",
        use_lean=False)
    requested = []

    def provider(request):
        criterion_id = request["criterion"]["id"]
        requirement = request["evidence_requirement"]
        item = requirement["item_id"]
        requested.append(criterion_id)
        decision = "met" if criterion_id == "a.identifies_137" else "not_met"
        quotes = [f"[{item}] {items[item]}"]
        if item == "b":
            # Auxiliary reference, intentionally NOT authorized for (b).
            quotes.append("[a] 137")
        return dict(
            decision=decision,
            justification=("A resposta não apresenta desenvolvimento equivalente "
                           "que satisfaça este critério." if decision == "not_met"
                           else "Identificação literal do número invertido."),
            quotes=quotes)

    evaluated, assessment = apply(
        pauta_for("TME2026P1"), bridge, solution,
        "Enunciado TME2026P1", provider=provider, item_sources=items)
    assert requested, "O fallback semântico deveria avaliar etapas pendentes"
    assert [x.points_awarded for x in assessment.items] == [1, 0, 0, 0]
    assert all(x.status == "decided" for x in assessment.items)
    assert assessment.score == 1
    assert assessment.max_score == 20
    assert assessment.needs_review  # Semântica não é certificado formal.
    negatives = [e for e in evaluated.evidence.obligations
                 if e.metadata.get("semantic_fallback", {}).get("decision") == "not_met"]
    assert negatives and all(e.status == "refuted" for e in negatives)
    assert not any(e.metadata.get("semantic_fallback", {}).get("error_type")
                   for e in negatives)
    for evidence in negatives:
        trace = evidence.metadata["semantic_fallback"]
        if evidence.obligation_id.startswith("b.") and "excluded_quote_sha256" in trace:
            assert trace["quote_scope"] == "negative_local_only"
            assert trace["quotes"]  # Retains a quote from the authorized item.
            assert all("[a]" not in q["text"] for q in trace["quotes"])


def test_positive_decision_with_only_cross_item_quote_stays_unverified():
    items = dict(a="137", b="20")
    solution = "[a] 137\n[b] 20"
    bridge, _ = audit_tme(
        "TME2026P1", items, solution_id="semantic-positive-scope",
        use_lean=False)

    def provider(request):
        return dict(decision="met", justification="Declaração externa indevida.",
                    quotes=["[a] 137"])

    evaluated, assessment = apply(
        pauta_for("TME2026P1"), bridge, solution,
        "Enunciado", provider=provider, item_sources=items)
    target = next(e for e in evaluated.evidence.obligations
                  if e.obligation_id == "b.reversed_number")
    trace = target.metadata.get("semantic_fallback")
    assert trace and trace["decision"] == "review"
    assert trace["error_type"] == "QuoteOutsideAuthorizedItem"
    assert target.status == "technical_error"
    assert assessment.items[1].status != "decided"


def test_true_provider_failure_is_not_transformed_into_automatic_zero():
    items = dict(b="20")
    bridge, _ = audit_tme(
        "TME2026P1", items, solution_id="semantic-provider-error",
        use_lean=False)

    def provider(_):
        raise RuntimeError("ProviderUnavailable")

    evaluated, assessment = apply(
        pauta_for("TME2026P1"), bridge, "[b] 20",
        "Enunciado", provider=provider, item_sources=items)
    assert any(e.metadata.get("semantic_fallback", {}).get("error_type")
               for e in evaluated.evidence.obligations)
    assert assessment.items[1].status != "decided"
    assert assessment.score is None
