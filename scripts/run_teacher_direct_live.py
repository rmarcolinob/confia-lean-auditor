#!/usr/bin/env python3
"""ConfIA 10/12: authenticated REAL SPECIALIZED + DYNAMIC demo.

No simulated providers, no automatic grading decisions, no unbounded API traffic.
The existing offline launcher remains unchanged. Digital solutions only: the
teacher-direct image/OCR producer is not yet integrated.
"""
import argparse
from decimal import Decimal
import hashlib
import json
import os
from pathlib import Path
import secrets
import sys
import threading
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "artifacts" / "teacher-direct-live-dec10"
MODEL_SEMANTIC = "gpt-6.1-sol"
MODEL_PREPARATION = "gpt-4.1"
# Conservative reservation based on historical project tariff assumptions;
# the API billing rate is independent and must be checked separately.
USD_PER_MILLION = {
    MODEL_SEMANTIC: (Decimal("2.50"), Decimal("10")),  # 30m cache writes may exceed uncached input rate
    MODEL_PREPARATION: (Decimal("2"), Decimal("8")),
}
CAP_USD = Decimal("10.00")
MAX_CALLS = 40
EXTENDED_CAP_USD = Decimal("25.00")
EXTENDED_MAX_CALLS = 100
# Separate, explicit opt-in for the DYNAMIC validation phase.
# These are cumulative TOTALS, never a fresh ledger or a billing ceiling.
DYNAMIC_CAP_USD = Decimal("35.00")
DYNAMIC_MAX_CALLS = 140
MAX_BODY_BYTES = 65536
MAX_INPUT_RESERVE = 100000
SEMANTIC_FORMATS = {"rubric_decision", "dynamic_credit_decision"}
PREPARATION_FORMATS = {"PreparationProposal", "SuggestedRubric", "SemanticReview"}


def utc():
    return datetime.now(timezone.utc).isoformat()


class DemoBudgetError(RuntimeError):
    """Stop inference rather than silently exceeding the demo envelope."""


class LiveBudget:
    def __init__(self, folder, *, authorize_extension=False, authorize_dynamic_run=False):
        self.folder = Path(folder)
        self.folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.ledger = self.folder / "provider-ledger.jsonl"
        self.lock = threading.Lock()
        self.calls = 0
        self.reserved = Decimal("0")
        self.cap_usd = CAP_USD
        self.max_calls = MAX_CALLS
        self.halted = False
        if authorize_extension and authorize_dynamic_run:
            raise DemoBudgetError("Autorize uma única fase de orçamento por inicialização.")
        if self.ledger.exists():
            entries = [json.loads(line) for line in self.ledger.read_text().splitlines()]
            if not entries or entries[0].get("kind") != "plan" or entries[0].get("cap_usd") != str(CAP_USD):
                raise DemoBudgetError("Ledger não reconhecido; nenhuma chamada será feita.")
            for entry in entries[1:]:
                if entry.get("kind") == "reserved":
                    self.calls += 1
                    self.reserved += Decimal(entry["reserved_usd"])
                elif entry.get("kind") == "halted":
                    self.halted = True
                elif entry.get("kind") == "budget_extension":
                    if (entry.get("cap_usd") != str(EXTENDED_CAP_USD)
                            or entry.get("max_calls") != EXTENDED_MAX_CALLS
                            or self.cap_usd != CAP_USD):
                        raise DemoBudgetError("Extensão do ledger inválida ou fora de ordem.")
                    self.cap_usd = EXTENDED_CAP_USD
                    self.max_calls = EXTENDED_MAX_CALLS
                elif entry.get("kind") == "dynamic_budget_extension":
                    if (entry.get("cap_usd") != str(DYNAMIC_CAP_USD)
                            or entry.get("max_calls") != DYNAMIC_MAX_CALLS
                            or self.cap_usd != EXTENDED_CAP_USD):
                        raise DemoBudgetError("Extensão DYNAMIC inválida ou fora de ordem.")
                    self.cap_usd = DYNAMIC_CAP_USD
                    self.max_calls = DYNAMIC_MAX_CALLS
        else:
            fd = os.open(str(self.ledger), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(fd, "w") as out:
                out.write(json.dumps(dict(kind="plan", at=utc(), cap_usd=str(CAP_USD),
                    max_calls=MAX_CALLS, semantic_model=MODEL_SEMANTIC,
                    preparation_model=MODEL_PREPARATION,
                    reservation_basis="project-historical-2026-11-not-a-billing-cap")) + "\n")
        if authorize_extension and self.cap_usd == CAP_USD:
            if self.halted or (self.folder / "STOP").exists():
                raise DemoBudgetError("Ensaio interrompido: revise a causa antes de autorizar mais chamadas.")
            # Original explicit extension: persisted and never reset.
            self.record(kind="budget_extension", cap_usd=str(EXTENDED_CAP_USD),
                        max_calls=EXTENDED_MAX_CALLS,
                        reason="explicit_operator_cli_authorization")
            self.cap_usd = EXTENDED_CAP_USD
            self.max_calls = EXTENDED_MAX_CALLS
        if authorize_dynamic_run and self.cap_usd != DYNAMIC_CAP_USD:
            if self.cap_usd != EXTENDED_CAP_USD or self.max_calls != EXTENDED_MAX_CALLS:
                raise DemoBudgetError("Fase DYNAMIC exige a extensão anterior (100 chamadas / US$ 25).")
            if self.halted or (self.folder / "STOP").exists():
                raise DemoBudgetError("Ensaio interrompido: diagnostique antes de autorizar a fase DYNAMIC.")
            # New explicit authorization expands the cumulative reserve only
            # after checking ledger continuity. No requests are sent here.
            self.record(kind="dynamic_budget_extension",
                        cap_usd=str(DYNAMIC_CAP_USD), max_calls=DYNAMIC_MAX_CALLS,
                        previous_cap_usd=str(EXTENDED_CAP_USD),
                        reason="explicit_operator_dynamic_validation")
            self.cap_usd = DYNAMIC_CAP_USD
            self.max_calls = DYNAMIC_MAX_CALLS

    def record(self, **fields):
        entry = dict(at=utc(), **fields)
        fd = os.open(str(self.ledger), os.O_WRONLY | os.O_APPEND, 0o600)
        with os.fdopen(fd, "w") as out:
            out.write(json.dumps(entry, ensure_ascii=False, sort_keys=True) + "\n")
            out.flush()
            os.fsync(out.fileno())

    def classify(self, request):
        if request.method != "POST" or str(request.url) != "https://api.openai.com/v1/responses":
            raise DemoBudgetError("Requisição externa fora do escopo autorizado.")
        raw = request.read()
        if len(raw) > MAX_BODY_BYTES:
            raise DemoBudgetError("Request excede limite de bytes do ensaio.")
        body = json.loads(raw)
        if body.get("store") is not False:
            raise DemoBudgetError("store=false é obrigatório.")
        if set(body) - {"model", "store", "max_output_tokens", "input", "text", "reasoning"}:
            raise DemoBudgetError("Parâmetros inesperados na API.")
        messages = body.get("input") or []
        if len(messages) != 2 or [m.get("role") for m in messages] != ["system", "user"]:
            raise DemoBudgetError("Envelope de mensagens desconhecido.")
        fmt = body.get("text", {}).get("format", {}).get("name")
        if fmt in SEMANTIC_FORMATS:
            group, model, output = "semantic", MODEL_SEMANTIC, 4000
            if body.get("reasoning") != {"effort": "medium"}:
                raise DemoBudgetError("Esforço semântico diferente do congelado.")
        elif fmt in PREPARATION_FORMATS:
            group, model, output = "preparation", MODEL_PREPARATION, 10000
            if body.get("reasoning"):
                raise DemoBudgetError("Raciocínio de preparação fora do plano.")
        else:
            raise DemoBudgetError("Schema de inferência não autorizado para este ensaio.")
        if body.get("model") != model or body.get("max_output_tokens") != output:
            raise DemoBudgetError("Modelo ou limite de tokens diferente do plano.")
        return group, model, output, raw

    def send(self, original, client, request, **kwargs):
        with self.lock:
            if self.halted or (self.folder / "STOP").exists():
                raise DemoBudgetError("Ensaio interrompido; não realizar novas chamadas.")
            try:
                group, model, output, raw = self.classify(request)
                input_rate, output_rate = USD_PER_MILLION[model]
                reserve = (Decimal(MAX_INPUT_RESERVE) * input_rate
                           + Decimal(output) * output_rate) / Decimal(1000000)
                if self.calls >= self.max_calls or self.reserved + reserve > self.cap_usd:
                    raise DemoBudgetError("Limite de chamadas/reserva atingido.")
                self.calls += 1
                self.reserved += reserve
                self.record(kind="reserved", call=self.calls, group=group,
                            model=model, reserved_usd=str(reserve),
                            cumulative_reserved_usd=str(self.reserved),
                            request_sha256=hashlib.sha256(raw).hexdigest())
                # No retry at the provider (the OpenAI clients use max_retries=0).
                kwargs["follow_redirects"] = False
                response = original(client, request, **kwargs)
                response.read()
                body = response.content
                if len(body) > 3 * 1024 * 1024:
                    raise DemoBudgetError("Resposta da API excedeu limite.")
                payload = json.loads(body)
                usage = payload.get("usage") or {}
                self.record(kind="response", call=self.calls, group=group,
                            http_status=response.status_code,
                            response_sha256=hashlib.sha256(body).hexdigest(),
                            response_id=payload.get("id"),
                            returned_model=payload.get("model"),
                            status=payload.get("status"),
                            input_tokens=usage.get("input_tokens"),
                            output_tokens=usage.get("output_tokens"))
                if response.status_code >= 300 or payload.get("status") != "completed":
                    raise DemoBudgetError("Resposta incompleta/erro da API; revisar o ledger.")
                return response
            except Exception as exc:
                self.halted = True
                self.record(kind="halted", call=self.calls, error_type=type(exc).__name__)
                raise DemoBudgetError("Inferência interrompida; consulte o ledger local.") from None


def configure():
    key = os.getenv("OPENAI_API_KEY")
    if not key:
        raise SystemExit(
            "OPENAI_API_KEY ausente neste terminal. Configure-a localmente; não cole no chat.")
    # Retain the one required secret only, prevent inherited demo/mock toggles.
    safe = {k: os.environ[k] for k in
            ("PATH", "HOME", "TMPDIR", "LANG", "LC_ALL", "TZ") if k in os.environ}
    os.environ.clear()
    os.environ.update(safe)
    os.environ["OPENAI_API_KEY"] = key
    os.environ.update(
        CONFIA_LEAN_AUDITOR_ROOT=str(ROOT), CONFIA_ENV="development",
        CONFIA_AUTH_ENABLED="1", CONFIA_COOKIE_SECURE="0",
        CONFIA_TME_DEMO_NO_AUTH="0", CONFIA_DYNAMIC_DEMO_ENABLED="0",
        CONFIA_ENABLE_LLM_FORMAL_STEPS="0", CONFIA_TME_SEMANTIC_ENABLED="0",
        CONFIA_DYNAMIC_LLM_ENABLED="1", CONFIA_SEMANTIC_LLM_ENABLED="1",
        CONFIA_DYNAMIC_POLICY="dynamic-semantic.v1",
        CONFIA_SPECIALIZED_POLICY="semantic-b-minimal.v1",
        CONFIA_DYNAMIC_MODEL=MODEL_PREPARATION,
        CONFIA_SEMANTIC_MODEL=MODEL_SEMANTIC,
        CONFIA_SEMANTIC_REASONING_EFFORT="medium",
    )
    DATA.mkdir(mode=0o700, parents=True, exist_ok=True)
    for name in ("AUTH", "INSTITUTIONAL", "SUBMISSIONS", "SUBMISSION_AUDITS",
                 "DYNAMIC", "TME_CASES", "TME_EXAMS", "ASSESSMENTS",
                 "ASSESSMENT_PARTICIPANTS", "TEACHER_DECISIONS", "SELF_STUDY"):
        os.environ["CONFIA_" + name + "_DIR"] = str(DATA / name.lower())
    sys.path.insert(0, str(ROOT / "app"))
    os.chdir(ROOT)


def account():
    from confia_lean_auditor.auth.store import AuthStore
    from confia_lean_auditor.auth.models import Role
    file = DATA / "local-login.json"
    if not file.exists():
        password = secrets.token_urlsafe(18)
        AuthStore(DATA / "auth").create_user(
            login="professor.live", display_name="Professor · ensaio com IA real",
            role=Role.TEACHER, password=password, tenant_id="demo-live",
            classroom_ids=[])
        fd = os.open(str(file), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w") as out:
            json.dump(dict(login="professor.live", password=password), out)
    return json.loads(file.read_text())


def preflight(app, credentials):
    from fastapi.testclient import TestClient
    with TestClient(app, headers={"Origin": "http://testserver"}) as client:
        if client.post("/auth/login", json=credentials).status_code != 200:
            raise SystemExit("Preflight: login não aprovado.")
        if client.get("/auth/me").json().get("role") != "TEACHER":
            raise SystemExit("Preflight: papel incorreto.")
        caps = client.get("/dynamic/capabilities").json()
        if not caps.get("rubric_suggestion_configured") or not caps.get("semantic_evaluation_configured"):
            raise SystemExit("Preflight: providers de rubrica e avaliação não configurados.")
        if client.get("/tme").status_code != 200:
            raise SystemExit("Preflight: interface TME indisponível.")
    print("Preflight local aprovado: autenticação, SPECIALIZED e DYNAMIC configurados.")
    print("Não foram executadas chamadas externas nem validado o modelo remoto.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--serve", action="store_true",
                        help="Executar servidor live com limite de inferências.")
    parser.add_argument("--port", type=int, default=8890)
    parser.add_argument("--authorize-extended-run", action="store_true",
                        help="Autorizar explicitamente até 100 chamadas e US$ 25 de reserva total, preservando o ledger.")
    parser.add_argument("--authorize-dynamic-run", action="store_true",
                        help="Autorizar a fase DYNAMIC: até 140 chamadas e US$ 35 de reserva TOTAL acumulada (+US$ 10), sem apagar o ledger.")
    args = parser.parse_args()
    if (args.authorize_extended_run or args.authorize_dynamic_run) and not args.serve:
        parser.error("A extensão precisa ser autorizada junto com --serve.")
    if args.authorize_extended_run and args.authorize_dynamic_run:
        parser.error("Selecione somente uma extensão de orçamento por inicialização.")
    configure()
    creds = account()
    from confia_lean_auditor.main import app
    preflight(app, creds)
    if not args.serve:
        return
    gate = LiveBudget(DATA / "budget-control",
                      authorize_extension=args.authorize_extended_run,
                      authorize_dynamic_run=args.authorize_dynamic_run)
    import httpx
    import uvicorn
    original = httpx.Client.send
    httpx.Client.send = lambda client, request, **kw: gate.send(original, client, request, **kw)
    print("ConfIA LIVE: http://127.0.0.1:%s/" % args.port, flush=True)
    print("Login:", creds["login"], "Senha local:", creds["password"], flush=True)
    print("SPECIALIZED: Lean + Semantic B; DYNAMIC: Grader + Reviewer + Reconciliation.", flush=True)
    print("Preparação DYNAMIC por IA habilitada. Captura manuscrita do percurso direto ainda depende da integração do Luis.", flush=True)
    print("Limite operacional: até", gate.max_calls, "chamadas; reserva máxima US$", gate.cap_usd, flush=True)
    print("Registros de chamadas:", gate.ledger, flush=True)
    uvicorn.run(app, host="127.0.0.1", port=args.port, workers=1)


if __name__ == "__main__":
    main()
