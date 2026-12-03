#!/usr/bin/env python3
"""Read-only diagnosis of an existing SPECIALIZED live audit (no API calls).

Show math states, Semantic B decisions/error categories and aggregate API
ledger status. Never print student text, full prompts, model responses,
credentials or personal identifiers.
"""
import argparse
from collections import Counter
from decimal import Decimal
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "artifacts" / "teacher-direct-live-dec10"


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def select_run(data, case_id=None):
    runs_folder = data / "submission_audits"
    if not runs_folder.is_dir():
        raise FileNotFoundError("Pasta das auditorias LIVE não encontrada.")
    submission_id = None
    if case_id:
        if not re.fullmatch(r"case_[0-9a-f]{32}", case_id):
            raise ValueError("Formato de case_id inválido.")
        case_path = data / "tme_cases" / case_id / "case.json"
        case = read_json(case_path)
        submission_id = case.get("submission_id")
        if not submission_id:
            raise ValueError("Caso ainda não vinculado a uma solução.")
    candidates = []
    for path in runs_folder.glob("aud_*.json"):
        if not path.is_file() or path.is_symlink():
            continue
        try:
            run = read_json(path)
        except (OSError, ValueError):
            continue
        if submission_id is not None and run.get("submission_id") != submission_id:
            continue
        if not str(run.get("problem_id", "")).startswith("TME"):
            continue
        if run.get("status") != "COMPLETED":
            continue
        if not isinstance(run.get("result"), dict):
            continue
        if run["result"].get("schema_version") != "tme-audit-result.v1":
            continue
        candidates.append((path.stat().st_mtime, path, run))
    if not candidates:
        raise FileNotFoundError("Nenhuma auditoria SPECIALIZED concluída encontrada neste escopo.")
    return max(candidates, key=lambda row: row[0])[2]


def ledger_summary(data):
    path = data / "budget-control" / "provider-ledger.jsonl"
    if not path.exists():
        return dict(ledger_presente=False)
    counts = Counter()
    state = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            event = json.loads(line)
        except ValueError:
            continue
        kind = event.get("kind")
        if kind in ("plan", "halted", "response"):
            state["ultimo_evento"] = kind
        if kind == "reserved":
            counts["requisicoes_reservadas"] += 1
            counts[f"grupo_{event.get('group', 'desconhecido')}"] += 1
            state["reserva_acumulada_usd"] = event.get("cumulative_reserved_usd")
        elif kind == "response":
            counts["respostas_recebidas"] += 1
            if event.get("http_status", 500) >= 300 or event.get("status") != "completed":
                counts["respostas_erro_ou_incompletas"] += 1
        elif kind == "halted":
            counts["interrupcoes"] += 1
            state["erro_interrupcao"] = event.get("error_type")
    return dict(ledger_presente=True, contagens=dict(counts), **state,
                interrompido=(data / "budget-control" / "STOP").exists()
                or counts["interrupcoes"] > 0)


def diagnose(run, data):
    result = run["result"]
    assessment = result.get("assessment") or {}
    totals = dict(
        nota_total=result.get("score"),
        maxima=result.get("max_score"),
        revisao_necessaria=result.get("needs_review"),
        politica=(result.get("context") or {}).get("semantic_policy")
    )
    items = [
        dict(item=item.get("item_id"), estado=item.get("status"),
             pontos_confirmados=item.get("known_points"),
             pontos_possiveis=item.get("possible_points"),
             pontuacao_atribuida=item.get("points_awarded"),
             maximo=item.get("max_points"),
             revisao_necessaria=item.get("needs_review"))
        for item in assessment.get("items", [])
    ]
    statuses, sem_decisions, errors = Counter(), Counter(), Counter()
    by_item = {}
    details = []
    for evidence in ((result.get("bridge") or {}).get("evidence") or {}).get("obligations", []):
        status = evidence.get("status") or "unknown"
        statuses[status] += 1
        trace = (evidence.get("metadata") or {}).get("semantic_fallback")
        if trace:
            decision = trace.get("decision") or "unknown"
            sem_decisions[decision] += 1
            if trace.get("error_type"):
                errors[trace["error_type"]] += 1
            if trace.get("quote_scope") == "negative_local_only":
                sem_decisions["not_met_aceito_com_citacao_auxiliar_excluida"] += 1
        obligation_id = evidence.get("obligation_id") or ""
        item_id = obligation_id.split(".")[0]
        if item_id not in by_item:
            by_item[item_id] = Counter()
        by_item[item_id][status] += 1
        if trace:
            by_item[item_id]["pareceres_registrados"] += 1
            if trace.get("error_type"):
                by_item[item_id]["erros_semanticos"] += 1
        details.append(dict(
            criterio=obligation_id,
            estado=status,
            origem=evidence.get("origin"),
            tentativa_semantica_registrada=bool(trace),
            decisao_semantica=trace.get("decision") if trace else None,
            erro_semantico=trace.get("error_type") if trace else None,
            resposta_do_modelo=bool((trace or {}).get("provider", {}).get("response_id")),
        ))
    return dict(problema=run.get("problem_id"),status_auditoria=run.get("status"),
                resumo=totals,itens=items,
                evidencias_por_estado=dict(statuses),
                pareceres_semanticos=dict(sem_decisions),
                erros_semanticos=dict(errors),
                resultados_semanticos_por_item={k:dict(v) for k,v in sorted(by_item.items())},
                obrigacoes=details,
                provider=ledger_summary(data))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case-id", help="Identificador do caso exibido na URL.")
    parser.add_argument("--data-dir", type=Path, default=DATA)
    parser.add_argument("--details", action="store_true",
                        help="Incluir estado de cada obrigação, sem texto do participante.")
    args = parser.parse_args(argv)
    try:
        data = args.data_dir.resolve(strict=True)
        run = select_run(data, args.case_id)
        report = diagnose(run, data)
        if not args.details:
            report.pop("obrigacoes", None)
        print(json.dumps(report, ensure_ascii=False, indent=2))
    except (OSError, ValueError) as exc:
        print("Diagnóstico indisponível: " + type(exc).__name__, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
