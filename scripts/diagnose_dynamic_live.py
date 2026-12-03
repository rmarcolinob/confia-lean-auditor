#!/usr/bin/env python3
"""Diagnose LIVE DYNAMIC budget/transport, read-only and without API calls.

Never logs API keys, prompts, solutions, PII, or provider response content.
The operational reserve is NOT an estimate of the user's actual API bill.
"""
import argparse
from collections import Counter
from decimal import Decimal
import json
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
        records = [json.loads(row) for row in ledger.read_text(encoding="utf-8").splitlines()]
        if not records or records[0].get("kind") != "plan" or records[0].get("cap_usd") != str(INITIAL_CAP_USD):
            raise ValueError("ledger_plan_mismatch")
        for event in records[1:]:
            kind = event.get("kind")
            counts[kind] += 1
            if kind == "budget_extension":
                if (event.get("cap_usd") != str(EXTENDED_CAP_USD)
                        or event.get("max_calls") != EXTENDED_MAX_CALLS
                        or cap != INITIAL_CAP_USD):
                    raise ValueError("budget_extension_invalid")
                cap, call_cap = EXTENDED_CAP_USD, EXTENDED_MAX_CALLS
            elif kind == "dynamic_budget_extension":
                if (event.get("cap_usd") != str(DYNAMIC_CAP_USD)
                        or event.get("max_calls") != DYNAMIC_MAX_CALLS
                        or event.get("previous_cap_usd") != str(EXTENDED_CAP_USD)
                        or cap != EXTENDED_CAP_USD):
                    raise ValueError("dynamic_budget_extension_invalid")
                cap, call_cap = DYNAMIC_CAP_USD, DYNAMIC_MAX_CALLS
            if kind == "reserved":
                calls += 1
                reserved += Decimal(str(event["reserved_usd"]))
                groups[str(event.get("group") or "unknown")] += 1
                models[str(event.get("model") or "unknown")] += 1
            elif kind == "halted":
                halted = True
                last_error = str(event.get("error_type") or "unknown")
            elif kind == "response":
                if event.get("http_status", 500) >= 300 or event.get("status") != "completed":
                    counts["response_errors"] += 1
        if calls != counts["reserved"]:
            raise ValueError("ledger_reservation_count_mismatch")
        stop_file = (folder / "STOP").exists()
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
            tipo_ultimo_erro=last_error,
            observacao="Reservas operacionais conservadoras; não são faturamento real.",
        )
    except (OSError, TypeError, ValueError, KeyError) as exc:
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
