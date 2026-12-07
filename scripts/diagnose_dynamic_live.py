#!/usr/bin/env python3
"""Diagnose LIVE DYNAMIC budget/transport, read-only and without API calls.

Never logs API keys, prompts, solutions, PII, or provider response content.
The operational reserve is NOT an estimate of the user's actual API bill.
"""
import argparse
from collections import Counter
from decimal import Decimal
import json
import runpy
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "artifacts" / "teacher-direct-live-dec10"
INITIAL_CAP_USD = Decimal("10.00")
INITIAL_MAX_CALLS = 40
EXTENDED_CAP_USD = Decimal("25.00")
EXTENDED_MAX_CALLS = 100
DYNAMIC_CAP_USD = Decimal("35.00")
DYNAMIC_MAX_CALLS = 140
# One read-only parser for the launcher and diagnostic; runpy does not run main.
LIVE = runpy.run_path(str(ROOT / "scripts" / "run_teacher_direct_live.py"))


def budget_report(data):
    folder = Path(data) / "budget-control"
    ledger = folder / "provider-ledger.jsonl"
    if not ledger.exists():
        return {
            "estado": "sem_ledger",
            "orientacao": "Inicie o servidor LIVE para criar o controle de chamadas.",
        }
    counts, groups, models = Counter(), Counter(), Counter()
    calls = 0
    reserved = Decimal("0")
    cap = INITIAL_CAP_USD
    call_cap = INITIAL_MAX_CALLS
    halted = False
    last_error = None
    try:
        if folder.is_symlink() or ledger.is_symlink():
            raise ValueError("ledger_symlink")
        state = LIVE["read_ledger"](ledger.read_bytes())
        records = state["records"]
        calls, reserved, cap, call_cap = state["calls"], state["reserved"], state["cap_usd"], state["max_calls"]
        halted = state["halted"]
        for event in records[1:]:
            kind = event["kind"]
            counts[kind] += 1
            if kind == "reserved":
                groups[event.get("group") if event.get("group") in {"preparation", "semantic"} else "unknown"] += 1
                models[event.get("model") if event.get("model") in {LIVE["MODEL_PREPARATION"], LIVE["MODEL_SEMANTIC"]} else "unknown"] += 1
            elif kind == "halted":
                last_error = LIVE["technical"](event.get("error_type")) or "unknown"
            elif kind == "response":
                status = event.get("http_status")
                if (type(status) is int and status >= 300) or event.get("status") != "completed":
                    counts["response_errors"] += 1
        response = state["response"] or {}
        diagnostic_event = next((r for r in reversed(records) if r.get("kind") == "diagnostic_authorized"), None)
        metadata = LIVE["selected_metadata"](dict(
            id=response.get("response_id"), model=response.get("returned_model"), status=response.get("status"),
            incomplete_details=dict(reason=response.get("incomplete_reason")),
            error=dict(code=response.get("provider_error_code"), type=response.get("provider_error_type")),
            usage={name: response.get(name) for name in ("input_tokens", "output_tokens", "total_tokens")}),
            http_status=response.get("http_status"), request_id=response.get("request_id"))
        for name, allowed in (("schema_name", LIVE["PREPARATION_FORMATS"] | LIVE["SEMANTIC_FORMATS"]),
                              ("model", {LIVE["MODEL_PREPARATION"], LIVE["MODEL_SEMANTIC"]})):
            value = response.get(name)
            if isinstance(value, str) and value in allowed:
                metadata[name] = value
        if type(response.get("max_output_tokens")) is int and response["max_output_tokens"] in {4000, 10000}:
            metadata["max_output_tokens"] = response["max_output_tokens"]
        stop_file = LIVE["manual_stop"](folder)
        # A preparation request reserves 100k input tokens + 10k output
        # tokens. Reuse the existing launcher's conservative assumptions.
        next_preparation = (Decimal(100000) * Decimal("2") +
                            Decimal(10000) * Decimal("8")) / Decimal(1000000)
        next_semantic = (Decimal(100000) * Decimal("2.50") +
                         Decimal(4000) * Decimal("10")) / Decimal(1000000)
        ready = not halted and not stop_file
        remaining_calls = max(0, call_cap-calls)
        remaining_reserve = max(Decimal(0), cap-reserved)
        can_semantic = ready and remaining_calls>0 and remaining_reserve>=next_semantic
        can_prep = ready and remaining_calls>0 and remaining_reserve>=next_preparation
        # Pilot rubric with two semantic criteria: Grader + independent Reviewer.
        # Deterministic checks can reduce this ceiling, but never assume that.
        expected_calls = 4
        can_two_criteria = (ready and remaining_calls >= expected_calls
                            and remaining_reserve >= next_semantic * expected_calls)
        return dict(
            estado=("interrompido" if halted or stop_file else
                    "limite_atingido" if not can_semantic else "disponivel"),
            chamadas_reservadas=calls, limite_chamadas=call_cap,
            chamadas_restantes=remaining_calls,
            reserva_acumulada_usd=str(reserved),
            reserva_maxima_usd=str(cap),
            reserva_restante_usd=str(remaining_reserve),
            proxima_chamada_semantica_reserva_usd=str(next_semantic),
            proxima_chamada_preparacao_reserva_usd=str(next_preparation),
            pode_chamada_semantica=can_semantic,
            pode_chamada_preparacao=can_prep,
            pode_ensaio_dynamic_2criterios_sem_preparacao_ia=can_two_criteria,
            reserva_pior_caso_ensaio_2criterios_usd=str(next_semantic * expected_calls),
            chamadas_por_grupo=dict(groups),
            chamadas_por_modelo=dict(models),
            respostas_recebidas=counts["response"],
            respostas_erro=counts["response_errors"],
            extensao_registrada=counts["budget_extension"]>0,
            extensao_dynamic_registrada=counts["dynamic_budget_extension"]>0,
            interrompido=halted or stop_file,
            parada_manual=stop_file,
            gatilho_interrupcao=("manual_stop" if stop_file else
                LIVE["interruption_kind"](state["halt"], response) if halted else None),
            motivo_incomplete=metadata.get("incomplete_reason", "motivo não registrado"),
            ultima_resposta=metadata,
            ledger_sha256=state["ledger_sha256"],
            halt_sha256=state["halt_sha256"],
            autorizacoes_diagnosticas=counts["diagnostic_authorized"],
            recuperacao_automatica=False,
            ultimo_diagnostico=(dict(schema=diagnostic_event["schema_name"],
                contrato=LIVE["event_contract"](diagnostic_event),
                consumido=any(r.get("kind") == "reserved" and r.get("diagnostic_authorization_id") == diagnostic_event["authorization_id"] for r in records),
                reinicio_nao_renova_permissao=True) if diagnostic_event else None),
            ensaio_rubrica=(dict(autorizado=True, chamadas_consumidas=state["trial"]["next"],
                maximo_chamadas=3, schemas=list(state["trial"]["event"]["schemas"]),
                contrato=LIVE["event_contract"](state["trial"]["event"]),
                encerrado=state["trial"]["closed"], aguardando_validacao=state["trial"]["awaiting"] is not None and not state["trial"]["closed"],
                reinicio_nao_renova_permissao=True) if state["trial"] else None),
            tipo_ultimo_erro=last_error,
            observacao="Reservas operacionais conservadoras; não são faturamento real.",
        )
    except (OSError, TypeError, ValueError, KeyError, ArithmeticError, LIVE["DemoBudgetError"]) as exc:
        return dict(estado="ledger_invalido", tipo_erro=type(exc).__name__,
                    orientacao="Revise o arquivo local sem alterá-lo.")


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=DATA)
    args=parser.parse_args(argv)
    outcome=budget_report(args.data_dir)
    print(json.dumps(outcome, ensure_ascii=False, indent=2))
    return 0 if outcome["estado"] not in {"ledger_invalido"} else 2


if __name__ == "__main__":
    sys.exit(main())
