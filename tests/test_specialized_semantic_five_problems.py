"""Cross-problem Semantic B integration, with a deterministic TEST provider.

The mocked negative opinions are *not* evidence of live-model accuracy.
They verify that all five prepared pautas can consume grounded not_met
observations and publish the PautaEngine decision without P1-only routing.
"""
import pytest

from confia_lean_auditor.tme.accepted_audit import pauta_for
from confia_lean_auditor.tme.registry import audit_tme
from confia_lean_auditor.semantic_policy.tme import apply


@pytest.mark.parametrize("n", range(1, 6))
def test_negative_semantic_verdict_reaches_pauta_in_every_problem(n):
    pid = f"TME2026P{n}"
    pauta = pauta_for(pid)
    assert pauta.max_score == 20
    items = {
        rule.id: f"Não apresentei o desenvolvimento matemático do item {rule.id}."
        for rule in pauta.items
    }
    source = "\n\n".join(f"[{key}] {value}" for key, value in items.items())
    bridge, baseline = audit_tme(
        pid, items, solution_id=f"semantic-five-p{n}", use_lean=False)
    attempts = []

    def negative_provider(request):
        obligation_id = request["criterion"]["id"]
        item = request["evidence_requirement"]["item_id"]
        assert item in items
        attempts.append((obligation_id, item))
        return dict(
            decision="not_met",
            justification="O texto explicitamente não apresenta o desenvolvimento requerido.",
            quotes=[f"[{item}] {items[item]}"])

    updated, outcome = apply(
        pauta, bridge, source, f"Enunciado do problema {n}",
        provider=negative_provider, item_sources=items)
    assert attempts, "Semantic B should receive outstanding obligations"
    assert [d.item_id for d in outcome.items] == [r.id for r in pauta.items]
    assert outcome.max_score == 20
    assert outcome.score == 0, (
        "All explicit non-solutions are not_met in the synthetic provider")
    assert all(d.status == "decided" and d.points_awarded == 0
               for d in outcome.items), [
                   (d.item_id, d.status, str(d.known_points),
                    str(d.possible_points), str(d.points_awarded))
                   for d in outcome.items
               ]
    assert outcome.needs_review, (
        "A semantic decision still recommends teacher review; this does "
        "not invalidate its numeric grade.")
    for evidence in updated.evidence.obligations:
        trace = evidence.metadata.get("semantic_fallback")
        if trace:
            assert trace["decision"] == "not_met"
            assert trace.get("error_type") is None
            assert evidence.status == "refuted"


@pytest.mark.parametrize("n", range(1, 6))
def test_model_unavailability_does_not_create_fictitious_zero(n):
    pid = f"TME2026P{n}"
    config = pauta_for(pid)
    values = {rule.id: f"Texto inconclusivo no item {rule.id}."
              for rule in config.items}
    source = "\n\n".join(f"[{item}] {text}" for item, text in values.items())
    bridge, _ = audit_tme(pid, values, solution_id=f"error-five-p{n}",
                          use_lean=False)

    def unavailable(_request):
        raise RuntimeError("TestProviderUnavailable")

    updated, result = apply(
        config, bridge, source, "Enunciado",
        provider=unavailable, item_sources=values)
    assert result.score is None or any(x.status != "decided"
                                       for x in result.items)
    assert any(e.metadata.get("semantic_fallback", {}).get("error_type")
               for e in updated.evidence.obligations)
