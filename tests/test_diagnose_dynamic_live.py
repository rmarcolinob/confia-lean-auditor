"""Read-only DYNAMIC preflight: synthetic ledger, no provider and no credentials."""
import json
import runpy
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
diagnostic=runpy.run_path(str(ROOT/"scripts"/"diagnose_dynamic_live.py"))
budget_report=diagnostic["budget_report"]


def ledger(tmp_path, *entries):
    folder=tmp_path/"budget-control"
    folder.mkdir()
    plan=dict(kind="plan",cap_usd="10.00",max_calls=40)
    path=folder/"provider-ledger.jsonl"
    path.write_text("".join(json.dumps(row)+"\n" for row in (plan,*entries)),
                    encoding="utf-8")
    return path


def test_empty_ledger_reports_no_calls_and_sufficient_two_criterion_budget(tmp_path):
    ledger(tmp_path)
    x=budget_report(tmp_path)
    assert x["estado"]=="disponivel"
    assert x["chamadas_restantes"]==40
    assert x["pode_ensaio_dynamic_2criterios_sem_preparacao_ia"] is True
    assert float(x["reserva_pior_caso_ensaio_2criterios_usd"])==1.16
    assert x["respostas_recebidas"]==0


def test_restart_from_extended_ledger_preserves_spend_and_history(tmp_path):
    ledger(tmp_path,
           dict(kind="reserved",group="semantic",model="gpt-6.1-sol",
                reserved_usd="0.2900"),
           dict(kind="response",http_status=200,status="completed"),
           dict(kind="budget_extension",cap_usd="25.00",max_calls=100))
    report=budget_report(tmp_path)
    assert report["limite_chamadas"]==100
    assert report["chamadas_reservadas"]==1
    assert report["chamadas_por_grupo"]=={"semantic":1}
    assert report["respostas_recebidas"]==1
    assert report["reserva_acumulada_usd"]=="0.2900"
    assert report["extensao_registrada"]


def test_budget_remaining_below_four_calls_requires_smaller_test(tmp_path):
    ledger(tmp_path,*(
        dict(kind="reserved",group="semantic",model="gpt-6.1-sol",
             reserved_usd="0.2400") for _ in range(38)))
    result=budget_report(tmp_path)
    assert result["chamadas_restantes"]==2
    assert result["pode_ensaio_dynamic_2criterios_sem_preparacao_ia"] is False
    assert result["estado"]=="disponivel"  # One call fits, but four do not.


def test_halted_ledger_is_not_reused_or_reset(tmp_path):
    path=ledger(tmp_path,dict(kind="halted",error_type="DemoBudgetError"))
    before=path.read_bytes()
    report=budget_report(tmp_path)
    assert report["interrompido"]
    assert report["estado"]=="interrompido"
    assert report["tipo_ultimo_erro"]=="DemoBudgetError"
    assert path.read_bytes()==before


def test_missing_ledger_does_not_create_files(tmp_path):
    assert budget_report(tmp_path)["estado"]=="sem_ledger"
    assert list(tmp_path.iterdir())==[]
