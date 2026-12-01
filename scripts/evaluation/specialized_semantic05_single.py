"""Experimento 05: uma avaliação semântica real, sem reiniciar servidores."""
import hashlib
import json
import os
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ART = ROOT / "artifacts/specialized-semantic-05-20261201"
CAP = Decimal("1.00")
RESERVE = (
    Decimal(100000) * 2 + Decimal(4000) * 10
) / Decimal(1000000)
MODEL = "gpt-6.1-sol"
SOLUTION = "43x+54=30"


def log(event, **fields):
    row = {
        "event": event,
        "at": datetime.now(timezone.utc).isoformat(),
        **fields,
    }
    with (ART / "ledger.jsonl").open("a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n")
        f.flush()
        os.fsync(f.fileno())


class OneCallProvider:
    def __init__(self):
        self.calls = 0
        self.metadata = {}
        self.raw = None

    def __call__(self, request):
        if self.calls:
            raise RuntimeError("ONE_CALL_ONLY_NO_RETRY")

        if (
            request.get("solution") != SOLUTION
            or request.get("criterion", {}).get("id")
                != "a.identifies_137"
            or request.get("rubric", {}).get("problem_id")
                != "TME2_P1_PILOT"
            or not request.get("accepted_item_evidence")
        ):
            raise RuntimeError("UNEXPECTED_EVALUATION_SCOPE")

        from confia_lean_auditor.semantic_policy.minimal_review import PROMPT

        wire = json.dumps(request, ensure_ascii=False)

        if len((PROMPT + wire).encode("utf-8")) > 65536:
            raise RuntimeError("PROMPT_EXCEEDS_APPROVED_ENVELOPE")

        if RESERVE > CAP:
            raise RuntimeError("BUDGET_CAP_EXCEEDED")

        self.calls += 1
        log(
            "reserved",
            call=1,
            model=MODEL,
            reserved_usd=str(RESERVE),
            authorized_cap_usd=str(CAP),
            request_sha256=hashlib.sha256(wire.encode()).hexdigest(),
        )

        try:
            from confia_lean_auditor.semantic_policy.service import (
                SemanticProvider,
            )

            delegate = SemanticProvider()
            response = delegate(request)

            self.metadata = delegate.metadata
            self.raw = response

            usage = self.metadata.get("usage") or {}
            cost = None

            if (
                isinstance(usage.get("input_tokens"), int)
                and isinstance(usage.get("output_tokens"), int)
            ):
                cost = (
                    Decimal(usage["input_tokens"]) * 2
                    + Decimal(usage["output_tokens"]) * 10
                ) / 1000000

            log(
                "response",
                call=1,
                model=self.metadata.get("model"),
                response_id=self.metadata.get("response_id"),
                status=self.metadata.get("status"),
                usage=usage,
                estimated_standard_cost_usd=(
                    str(cost) if cost is not None else None
                ),
            )
            return response

        except Exception as exc:
            log(
                "stopped",
                call=1,
                error_type=type(exc).__name__,
            )
            raise


def main():
    if not os.getenv("OPENAI_API_KEY"):
        raise SystemExit("PARE: chave ausente neste terminal.")

    if ART.exists():
        raise SystemExit(
            f"PARE: experimento já registrado em {ART}. Não repetir."
        )

    os.environ.update(
        CONFIA_TME_SEMANTIC_ENABLED="0",
        CONFIA_SEMANTIC_LLM_ENABLED="1",
        CONFIA_SEMANTIC_MODEL=MODEL,
        CONFIA_SEMANTIC_REASONING_EFFORT="medium",
        CONFIA_SPECIALIZED_POLICY="semantic-b-minimal.v1",
    )

    from confia_lean_auditor.tme.registry import audit_tme
    from confia_lean_auditor.tme.accepted_audit import pauta_for
    from confia_lean_auditor.semantic_policy.tme import apply
    from confia_lean_auditor.core.problem_catalog import (
        list_tme_problem_catalog,
    )

    bridge, baseline = audit_tme(
        "TME2026P1",
        {"a": SOLUTION},
        solution_id="exp05-negative-a",
        use_lean=False,
    )

    assert baseline.items[0].status == "indeterminate", (
        "Baseline inesperada: não gastar."
    )

    catalog = list_tme_problem_catalog(ROOT)
    statement = next(
        p["statement"] for p in catalog
        if p["id"] == "TME2026P1"
    )

    ART.mkdir(parents=True, exist_ok=False)
    (ART / "ledger.jsonl").touch(mode=0o600, exist_ok=False)

    log(
        "plan",
        authorized_cap_usd=str(CAP),
        max_calls=1,
        reserved_usd=str(RESERVE),
        model=MODEL,
        sample="TME2026P1:item-a:negative",
        lean=False,
        retries=0,
    )

    gated = OneCallProvider()

    result_bridge, assessment = apply(
        pauta_for("TME2026P1"),
        bridge,
        SOLUTION,
        statement,
        provider=gated,
        item_sources={"a": SOLUTION},
    )

    item = assessment.items[0]

    evidence = next(
        e for e in result_bridge.evidence.obligations
        if e.obligation_id == "a.identifies_137"
    )

    trace = evidence.metadata.get("semantic_fallback") or {}
    quotes = trace.get("quotes") or []

    passed = (
        gated.calls == 1
        and trace.get("decision") == "not_met"
        and not trace.get("error_type")
        and bool(quotes)
        and item.status == "decided"
        and item.points_awarded == 0
        and all(
            other.status != "decided"
            for other in assessment.items[1:]
        )
    )

    summary = {
        "result": "PASSOU" if passed else "NAO_COMPROVADO",
        "model": MODEL,
        "request_count": gated.calls,
        "decision": trace.get("decision"),
        "error_type": trace.get("error_type"),
        "response": gated.raw,
        "criterion_id": "a.identifies_137",
        "item_a": {
            "status": item.status,
            "awarded": str(item.points_awarded),
            "max_points": str(item.max_points),
        },
        "global_status": (
            "indeterminado"
            if any(x.status != "decided" for x in assessment.items)
            else "decidido"
        ),
        "reserve_usd": str(RESERVE),
        "provider_metadata": gated.metadata,
    }

    (ART / "summary.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False)
    )

    print("\nEXPERIMENTO 05 — RESULTADO")
    print("Chamadas reais:", gated.calls)
    print("Reserva preventiva: US$", RESERVE)
    print("Decisão Semantic B:", trace.get("decision"))
    print("Erro:", trace.get("error_type"))
    print(
        "Justificativa:",
        (gated.raw or {}).get("justification", "—"),
    )
    print(
        "Item (a):",
        item.status,
        item.points_awarded,
        "/",
        item.max_points,
    )
    print("Questão completa:", summary["global_status"])
    print("VEREDITO:", summary["result"])
    print("Registros:", ART)


if __name__ == "__main__":
    main()
