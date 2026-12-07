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


def test_realistic_86_calls_old_limit_24_94_then_explicit_dynamic_phase(tmp_path):
    old = [dict(kind="budget_extension", cap_usd="25.00", max_calls=100)]
    for index in range(86):
        old.extend([
            dict(kind="reserved", group="semantic", model="gpt-6.1-sol",
                 reserved_usd="0.29", call=index+1),
            dict(kind="response", http_status=200, status="completed", call=index+1),
        ])
    path = ledger(tmp_path, *old)
    before = budget_report(tmp_path)
    assert before["reserva_acumulada_usd"] == "24.94"
    assert before["reserva_restante_usd"] == "0.06"
    assert before["estado"] == "limite_atingido"
    assert before["chamadas_restantes"] == 14
    assert before["pode_ensaio_dynamic_2criterios_sem_preparacao_ia"] is False
    original = path.read_bytes()
    with path.open("a", encoding="utf-8") as out:
        out.write(json.dumps(dict(
            kind="dynamic_budget_extension", cap_usd="35.00",
            max_calls=140, previous_cap_usd="25.00"))+"\n")
    after = budget_report(tmp_path)
    assert path.read_bytes().startswith(original)
    assert after["estado"] == "disponivel"
    assert after["limite_chamadas"] == 140
    assert after["chamadas_reservadas"] == 86
    assert after["chamadas_restantes"] == 54
    assert after["reserva_acumulada_usd"] == "24.94"
    assert after["reserva_restante_usd"] == "10.06"
    assert after["pode_ensaio_dynamic_2criterios_sem_preparacao_ia"] is True
    assert after["extensao_dynamic_registrada"] is True
    assert after["respostas_recebidas"] == 86


def test_invalid_out_of_order_dynamic_extension_fails_closed(tmp_path):
    ledger(tmp_path, dict(
        kind="dynamic_budget_extension", cap_usd="35.00",
        max_calls=140, previous_cap_usd="25.00"))
    result = budget_report(tmp_path)
    assert result["estado"] == "ledger_invalido"


def test_duplicate_dynamic_extension_fails_closed(tmp_path):
    ledger(tmp_path,
           dict(kind="budget_extension",cap_usd="25.00",max_calls=100),
           dict(kind="dynamic_budget_extension",cap_usd="35.00",
                max_calls=140,previous_cap_usd="25.00"),
           dict(kind="dynamic_budget_extension",cap_usd="35.00",
                max_calls=140,previous_cap_usd="25.00"))
    assert budget_report(tmp_path)["estado"] == "ledger_invalido"


def test_legacy_incident_115_preserves_unknown_reason_and_exact_reserves(tmp_path):
    from decimal import Decimal
    rows = [dict(kind="budget_extension", cap_usd="25.00", max_calls=100),
            dict(kind="dynamic_budget_extension", cap_usd="35.00", max_calls=140, previous_cap_usd="25.00")]
    total = Decimal(0)
    for call in range(1, 116):
        prep = call >= 114
        amount = Decimal("0.28" if prep else "0.29")
        total += amount
        rows.append(dict(kind="reserved", call=call, group="preparation" if prep else "semantic",
            model="gpt-4.1" if prep else "gpt-6.1-sol", reserved_usd=str(amount), cumulative_reserved_usd=str(total)))
        rows.append(dict(kind="response", call=call, http_status=200,
            status="incomplete" if call == 115 else "completed", output_tokens=0 if call == 115 else 10,
            input_tokens=3558, returned_model="gpt-4.1-2025-04-14"))
    rows.append(dict(kind="halted", call=115, error_type="DemoBudgetError"))
    path = ledger(tmp_path, *rows)
    original = path.read_bytes()
    result = budget_report(tmp_path)
    assert result["estado"] == "interrompido"
    assert result["gatilho_interrupcao"] == "provider_incomplete"
    assert result["motivo_incomplete"] == "motivo não registrado"
    assert result["ultima_resposta"]["output_tokens"] == 0
    assert "incomplete_reason" not in result["ultima_resposta"]
    assert "schema_name" not in result["ultima_resposta"]
    assert result["chamadas_reservadas"] == 115 and result["limite_chamadas"] == 140
    assert result["reserva_acumulada_usd"] == "33.33" and result["reserva_restante_usd"] == "1.67"
    assert not result["parada_manual"] and not result["pode_chamada_preparacao"]
    assert len(result["ledger_sha256"]) == len(result["halt_sha256"]) == 64
    assert path.read_bytes() == original


def test_unknown_legacy_error_is_not_inferred_as_budget_or_filter(tmp_path):
    ledger(tmp_path, dict(kind="halted", error_type="DemoBudgetError"))
    result = budget_report(tmp_path)
    assert result["gatilho_interrupcao"] == "unknown"
    assert result["motivo_incomplete"] == "motivo não registrado"


def test_new_metadata_is_reported_read_only_and_stop_is_distinct(tmp_path):
    path = ledger(tmp_path,
        dict(kind="reserved", call=1, group="preparation", model="gpt-4.1", reserved_usd="0.28"),
        dict(kind="response", call=1, http_status=200, status="incomplete", incomplete_reason="max_output_tokens",
             schema_name="SuggestedRubric", max_output_tokens=10000, request_id="req-synthetic", model="gpt-4.1"),
        dict(kind="halted", call=1, error_type="DemoBudgetError", failure_kind="provider_incomplete"))
    original = path.read_bytes()
    result = budget_report(tmp_path)
    assert result["motivo_incomplete"] == "max_output_tokens"
    assert result["ultima_resposta"]["schema_name"] == "SuggestedRubric"
    assert result["ultima_resposta"]["request_id"] == "req-synthetic"
    (path.parent / "STOP").touch()
    result = budget_report(tmp_path)
    assert result["parada_manual"] and result["gatilho_interrupcao"] == "manual_stop"
    assert path.read_bytes() == original


def test_diagnostic_does_not_echo_legacy_free_text_fields(tmp_path):
    ledger(tmp_path, dict(kind="reserved", reserved_usd="0.28", model="PRIVATE MODEL", group="PRIVATE GROUP"),
           dict(kind="response", status="incomplete", http_status=200, incomplete_reason="PRIVATE REASON",
                response_id="PRIVATE ID", output_tokens="PRIVATE TOKENS", provider_error_code="PRIVATE ERROR"),
           dict(kind="halted", error_type="PRIVATE ERROR MESSAGE"))
    report = budget_report(tmp_path)
    assert "PRIVATE" not in json.dumps(report)
    assert report["motivo_incomplete"] == "motivo não registrado"
