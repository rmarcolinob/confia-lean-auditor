"""Synthetic read-only tests; no API, no regrading, no human score changes."""
import json
from pathlib import Path
import runpy

ROOT = Path(__file__).resolve().parents[1]
DIAG = runpy.run_path(str(ROOT / "scripts/diagnose_specialized_live.py"))


def fixture(tmp_path):
    case_id = "case_" + "a" * 32
    submission_id = "sub_" + "b" * 32
    cases = tmp_path / "tme_cases" / case_id
    cases.mkdir(parents=True)
    (cases / "case.json").write_text(json.dumps(dict(submission_id=submission_id)))
    runs = tmp_path / "submission_audits"
    runs.mkdir()
    run = dict(
        audit_run_id="aud_" + "c" * 64,
        submission_id=submission_id, problem_id="TME2026P1", status="COMPLETED",
        source=dict(solution_text="NOME DO ALUNO: NÃO EXIBIR"),
        result=dict(schema_version="tme-audit-result.v1",
            score=None, max_score=20, needs_review=True,
            context=dict(semantic_policy="semantic-b-minimal.v1"),
            assessment=dict(items=[
                dict(item_id="a", status="indeterminate", known_points="1",
                     possible_points="3",points_awarded="1", max_points="3",
                     needs_review=True)]),
            bridge=dict(evidence=dict(obligations=[
                dict(obligation_id="a.identifies_137",status="supported", origin="deterministic"),
                dict(obligation_id="a.constructs_subtraction",status="indeterminate",
                     origin="semantic",metadata=dict(semantic_fallback=dict(
                         decision="review",error_type="DemoBudgetError",
                         provider=dict(model="gpt-6.1-sol"),response=dict(
                             justification="NOME DO ALUNO: NÃO EXIBIR")))),
            ]))))
    (runs / ("aud_" + "c" * 64 + ".json")).write_text(json.dumps(run))
    folder = tmp_path / "budget-control"
    folder.mkdir()
    (folder / "provider-ledger.jsonl").write_text("\n".join([
        json.dumps(dict(kind="plan",cap_usd="10.00")),
        json.dumps(dict(kind="reserved",group="semantic",
                        cumulative_reserved_usd="0.30")),
        json.dumps(dict(kind="halted",error_type="DemoBudgetError")),
    ]))
    return case_id


def test_summarizes_exact_case_and_makes_failure_visible_without_leaking_content(tmp_path):
    case_id = fixture(tmp_path)
    run = DIAG["select_run"](tmp_path, case_id)
    data = DIAG["diagnose"](run, tmp_path)
    assert data["resumo"]["nota_total"] is None
    assert data["itens"][0]["pontos_confirmados"] == "1"
    assert data["pareceres_semanticos"] == {"review": 1}
    assert data["erros_semanticos"] == {"DemoBudgetError": 1}
    assert data["provider"]["interrompido"] is True
    assert data["resultados_semanticos_por_item"]["a"]["pareceres_registrados"] == 1
    assert data["provider"]["contagens"]["requisicoes_reservadas"] == 1
    assert data["obrigacoes"][0]["tentativa_semantica_registrada"] is False
    assert data["obrigacoes"][1]["tentativa_semantica_registrada"] is True
    assert "NOME DO ALUNO" not in json.dumps(data,ensure_ascii=False)


def test_unrelated_case_is_not_substituted(tmp_path):
    fixture(tmp_path)
    try:
        DIAG["select_run"](tmp_path, "case_" + "f" * 32)
    except FileNotFoundError:
        pass
    else:
        raise AssertionError("Outro caso não pode ser selecionado silenciosamente.")
