"""Meeting acceptance: real HTTP/storage/engines; explicitly simulated opinions only."""
from decimal import Decimal
from pathlib import Path
import hashlib

import pytest
from test_teacher_direct import direct, receive, audit, history, post
from test_core_auth import auth_case
from confia_lean_auditor.semantic_policy.service import SemanticProvider

SOURCE = Path(__file__).parent / "fixtures/dec10_p5a_structural.txt"
SOLUTION = SOURCE.read_text()


def simulated_p5(monkeypatch, *, enumeration="review", fail_structural=False):
    calls = []
    reasons = {
        "a.candidate": "A lista (3, 3, 3, 2) tem termos positivos e soma 11: decomposição válida.",
        "a.product": "O produto 3 × 3 × 3 × 2 é 54, como escrito na solução.",
        "a.structural_max": "Eliminar 1 aumenta o produto; para n ≥ 5, 3(n−3)>n. "
            "Trocar 4 por 2+2 preserva o produto e 2+2+2 por 3+3 o aumenta. "
            "Restam 2 e 3, com no máximo dois 2; soma 11 exige três 3 e um 2. "
            "Logo 54 é máximo, sem necessidade de enumeração.",
    }
    def provider(self, request):
        cid = request["criterion"]["id"]
        calls.append(cid)
        self.metadata = dict(provider="SIMULATED_OFFLINE", model="manual-p5a-fixture", llm_used=False)
        assert request["solution"] == SOLUTION
        assert all(e["item_id"] == "a" for e in request["accepted_item_evidence"])
        if cid == "a.enumeration":
            if enumeration == "error":
                raise TimeoutError("SIMULATED_OFFLINE: unused alternative unavailable")
            return dict(decision=enumeration, justification="SIMULADO: não há enumeração; examinar a via estrutural alternativa.", quotes=[])
        if fail_structural and cid == "a.structural_max":
            raise TimeoutError("SIMULATED_OFFLINE: required opinion unavailable")
        assert cid in reasons, cid
        return dict(decision="met", justification="SIMULADO OFFLINE: " + reasons[cid], quotes=[SOLUTION])
    monkeypatch.setattr(SemanticProvider, "__call__", provider)
    return calls


@pytest.mark.parametrize("enumeration", ["not_met", "review", "error"])
@pytest.mark.parametrize("final_points", ["6", "5"])
def test_p5a_six_points_structural_alternative_decision_reload(direct, monkeypatch, enumeration, final_points):
    client, factory, _ = direct
    assert hashlib.sha256(SOLUTION.encode()).hexdigest() == "a690ce83ec70957e2d655e0507e0c83d3436811ba2b6716c28f7683c836904c4"
    calls = simulated_p5(monkeypatch, enumeration=enumeration)
    case = receive(client, "TME2026P5", SOLUTION, tme_item_id="a")
    run = audit(client, case)
    result = run["result"]
    item = next(i for i in result["assessment"]["items"] if i["item_id"] == "a")
    assert item["status"] == "decided"
    assert Decimal(item["points_awarded"]) == Decimal(item["max_points"]) == 6
    # Unchanged rubric owns the 2+1+3 arithmetic and the alternative-path choice.
    assert [Decimal(i["points_awarded"]) for i in item["children"]] == [2, 1, 3]
    assert result["score"] is None  # This is item (a), never an invented whole-exam grade.
    assert calls == ["a.candidate", "a.product", "a.enumeration", "a.structural_max"]
    evidence = {e["obligation_id"]: e for e in result["bridge"]["evidence"]["obligations"]}
    for cid in ("a.candidate", "a.product", "a.structural_max"):
        trace = evidence[cid]["metadata"]["semantic_fallback"]
        assert trace["formal_certification"] is False and trace["quotes"]
        assert trace["provider"]["llm_used"] is False
        assert trace["response"]["justification"].startswith("SIMULADO OFFLINE:")
    base, tid, h = history(client, case)
    repeated = post(client, base + "/audits", dict(transcription_id=tid,
        revision_number=h["revisions"][-1]["revision_number"], acceptance_id=h["acceptances"][-1]["acceptance_id"]))
    assert repeated == run and len(calls) == 4
    body = dict(audit_run_id=run["audit_run_id"], tme_item_id="a", max_points="6", final_points=final_points)
    if final_points != "6":
        assert client.post(base + "/decision", json=body).status_code == 422
        body["override_reason"] = "Decisão docente de teste, distinta da sugestão automática preservada."
    decision = post(client, base + "/decision", body, 201)
    assert Decimal(decision["suggested_points"]) == 6
    assert Decimal(decision["final_points"]) == Decimal(final_points)
    resumed = factory("direct.teacher")
    assert resumed.get(base + "/decision").json() == decision
    assert resumed.get(base + "/original-text").json()["text"] == SOLUTION
    assert resumed.get(base + "/audits").json()[0]["result"] == result


def test_required_provider_failure_is_not_zero_and_explicit_retry_preserves_history(direct, monkeypatch):
    client, _, _ = direct
    simulated_p5(monkeypatch, fail_structural=True)
    case = receive(client, "TME2026P5", SOLUTION, tme_item_id="a")
    first = audit(client, case)
    a = first["result"]["assessment"]["items"][0]
    assert a["status"] != "decided" and Decimal(a["known_points"]) == 3
    assert first["result"]["score"] is None
    base, tid, h = history(client, case)
    body = dict(transcription_id=tid, revision_number=h["revisions"][-1]["revision_number"],
                acceptance_id=h["acceptances"][-1]["acceptance_id"])
    assert post(client, base + "/audits", body) == first
    simulated_p5(monkeypatch)
    recovered = post(client, base + "/audits", {**body, "execution_key": "explicit-offline-recovery"})
    assert recovered["audit_run_id"] != first["audit_run_id"]
    assert Decimal(recovered["result"]["assessment"]["items"][0]["points_awarded"]) == 6
    assert len(client.get(base + "/audits").json()) == 2
    assert client.get(base + "/original-text").json()["text"] == SOLUTION


@pytest.mark.parametrize("final_points", ["10", "9"])
def test_same_teacher_switches_modes_dynamic_numeric_suggestion_and_decision(direct, monkeypatch, final_points):
    from test_dec10_integration import QUESTION, CRITERIA
    client, factory, _ = direct
    session = dict(client.cookies)
    identity = client.get('/auth/me').json()
    simulated_p5(monkeypatch)
    specialized = receive(client, 'TME2026P5', SOLUTION, tme_item_id='a')
    p5run = audit(client, specialized)
    doc = post(client, '/dynamic/problems', dict(statement=QUESTION, max_score='10', correction_mode='DYNAMIC'), 201)
    pid = doc['problem']['problem_id']
    doc = post(client, f'/dynamic/problems/{pid}/rubrics', dict(expected_revision=doc['revision'],
        statement_version=1, max_score='10', criteria=CRITERIA), 201)
    doc = post(client, f"/dynamic/problems/{pid}/rubrics/{doc['rubrics'][-1]['rubric_id']}/approve",
               dict(expected_revision=doc['revision'], acknowledge_warnings=True))
    text = 'A área é 3 × 5 = 15 cm². Multiplico comprimento pela largura. Cada lado está em cm; cm × cm = cm².'
    calls = []
    def dynamic_opinion(self, request):
        calls.append(request)
        self.metadata = dict(provider='SIMULATED_OFFLINE', model='manual-area-fixture', llm_used=False)
        reason = ('3 × 5 = 15 aplica corretamente comprimento vezes largura.'
                  if request['criterion']['criterion_id'] == 'area'
                  else 'A solução justifica cm² pelo produto explícito cm × cm.')
        return dict(decision='met', justification='SIMULADO OFFLINE: ' + reason, quotes=[text])
    monkeypatch.setattr(SemanticProvider, '__call__', dynamic_opinion)
    case = receive(client, pid, text)
    run = audit(client, case)
    assert run['result']['score'] == 10
    assert [Decimal(str(d['suggested_points'])) for d in run['result']['decisions']] == [6, 4]
    base = f"/dynamic/attempts/{case['case_id']}/audits/{run['audit_run_id']}"
    review = post(client, base + '/independent-reviews', dict(execution_key='offline-acceptance'), 201)['review']
    rec = post(client, base + '/reconciliations', dict(independent_review_id=review['review_id']), 201)['reconciliation']
    assert Decimal(rec['reconciled_suggested_score']) == 10
    assert not rec['technical_uncertainty'] and len(calls) == 4
    assert all(d['semantic_trace']['formal_certification'] is False for d in run['result']['decisions'])
    decision = post(client, f"/tme/cases/{case['case_id']}/decision", dict(
        audit_run_id=run['audit_run_id'], reconciliation_id=rec['reconciliation_id'],
        max_points='10', final_points=final_points,
        override_reason='Decisão docente sintética, separada da sugestão matemática preservada.'), 201)
    assert Decimal(decision['suggested_points']) == 10
    assert Decimal(decision['final_points']) == Decimal(final_points)
    assert client.get('/auth/me').json() == identity and dict(client.cookies) == session
    cases = client.get('/tme/cases').json()
    assert {c['case_id'] for c in cases} == {specialized['case_id'], case['case_id']}
    resumed = factory('direct.teacher')
    assert resumed.get(base + '/reconciliations').json()[0]['reconciliation'] == rec
    assert resumed.get(f"/tme/cases/{case['case_id']}/decision").json() == decision
    assert resumed.get(f"/tme/cases/{specialized['case_id']}/audits").json()[0]['result'] == p5run['result']
