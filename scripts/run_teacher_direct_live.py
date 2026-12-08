#!/usr/bin/env python3
"""ConfIA 10/12: authenticated SPECIALIZED + DYNAMIC reference.

--offline opens the same persistent reference with external providers disabled.
LIVE retains the existing budget/authorization gate. No simulated providers or
automatic teacher decisions are installed by either mode. Image/PDF sources use
the existing teacher-confirmed transcription; automatic OCR is not integrated.
"""
import argparse
from contextlib import contextmanager
import fcntl
import re
from decimal import Decimal
import hashlib
import json
import os
from pathlib import Path
import secrets
import sys
import threading
import socket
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
# One cumulative, explicitly authorized operational budget; prior ledger is immutable.
OPERATIONAL_CAP_USD = Decimal("100.00")
OPERATIONAL_MAX_CALLS = 400
MAX_BODY_BYTES = 65536
MAX_INPUT_RESERVE = 100000
SEMANTIC_FORMATS = {"rubric_decision", "dynamic_credit_decision"}
# Keep the historical tuple unchanged: old ledger events must keep their meaning.
PREPARATION_FORMATS = {"PreparationProposal", "PreparationDraft", "SuggestedRubric", "SemanticReview"}
RUBRIC_TRIAL_SCHEMAS = ("PreparationProposal", "SuggestedRubric", "SemanticReview")
PREPARATION_WIRE_SCHEMAS = {"legacy": "PreparationProposal", "draft-v1": "PreparationDraft"}
TEACHER_CONTRACT_ENV = "CONFIA_DYNAMIC_TEACHER_PREPARATION_CONTRACT"
# One operator-authorized, P5(a)-only semantic window; no engine changes.
SEMANTIC_TRIAL_SCHEMA = "rubric_decision"
SEMANTIC_TRIAL_PROBLEM = "TME2026P5"
SEMANTIC_TRIAL_ITEM = "a"
SEMANTIC_TRIAL_MAX_REQUESTS = 3
SEMANTIC_TRIAL_RESERVE = Decimal("0.29")
INCIDENT_126_PROBLEM = "dyn_a7302d5b81ff45fe8ff3deba86efed90"
RECOVERY_MAX_REQUESTS = 40


def recoverable_operation(halt, response, resume):
    """Require new consent; only the diagnosed, bounded incident 130 is eligible.

    Generic content validation errors remain blocked. The response-130 exception
    requires the original successful transport and its specific ledger envelope,
    plus the prior authorized recovery. It never validates or approves the rubric.
    """
    if halt is None:
        return resume is not None  # An interrupted session still needs new consent.
    if halt.get('failure_kind') == 'operational_window_exhausted':
        return resume is not None
    response = response or {}
    if halt.get('failure_kind') == 'content_validation_error':
        # The historical call 130 completed HTTP transport but its rubric was
        # rejected by the existing Pydantic validators (five documented errors).
        # No general recovery from malformed outputs, refusal or unknown errors.
        return (
            halt.get('call') == 130
            and halt.get('error_type') == 'ProviderFailure'
            and response.get('call') == 130
            and response.get('schema_name') == 'SuggestedRubric'
            and response.get('model') == MODEL_PREPARATION
            and response.get('status') == 'completed'
            and response.get('http_status') == 200
            and type(response.get('input_tokens')) is int
            and response['input_tokens'] == 4173
            and type(response.get('output_tokens')) is int
            and response['output_tokens'] == 1606
            and response.get('max_output_tokens') == 10000
            and not response.get('incomplete_reason')
            and not response.get('refusal')
            and not response.get('provider_error_code')
            and not response.get('provider_error_type')
            and isinstance(resume, dict)
            and resume.get('starting_calls') == 128
            and resume.get('problem_id') == INCIDENT_126_PROBLEM
            and resume.get('rubric_schema_version') == 'SuggestedRubric.v2'
            and resume.get('authorization_scope') ==
                'existing_teacher_workflows_SPECIALIZED_and_DYNAMIC'
        )
    return (halt.get('failure_kind') == 'provider_incomplete'
            and response.get('status') == 'incomplete' and response.get('http_status') == 200
            and response.get('incomplete_reason') == 'max_output_tokens'
            and not response.get('refusal') and not response.get('provider_error_code')
            and not response.get('provider_error_type'))


def operational_recovery_plan(data, max_requests):
    """Read-only plan. It grants nothing until the operator explicitly consumes it."""
    from confia_lean_auditor.dynamic.store import DynamicStore
    from confia_lean_auditor.dynamic.models import model_sha256
    from confia_lean_auditor.submissions.integrity import canonical_sha256
    from confia_lean_auditor.dynamic.provider import RUBRIC_SCHEMA_VERSION
    data = Path(data)
    folder = data / 'budget-control'
    ledger = folder / 'provider-ledger.jsonl'
    if (type(max_requests) is not int or not 1 <= max_requests <= RECOVERY_MAX_REQUESTS
            or any(p.is_symlink() for p in (data, folder, ledger, data / 'dynamic')) or manual_stop(folder)):
        raise DemoBudgetError('Plano de recuperação inválido ou parada manual ativa.')
    state = read_ledger(ledger.read_bytes())
    # First opening is tied to the recurrent 128 incident and its validated 127 preparation.
    initial = not any(r['kind'] == 'operational_recovery_authorized' for r in state['records'])
    if (not state['operational'] or state['pending'] is not None
            or not recoverable_operation(state['halt'], state['response'], state['recovery'])
            or state['calls'] + max_requests > state['max_calls']
            or state['reserved'] + Decimal('0.29') * max_requests > state['cap_usd']
            or RUBRIC_SCHEMA_VERSION != 'SuggestedRubric.v2'):
        raise DemoBudgetError('Interrupção ou limites incompatíveis; recuperação bloqueada.')
    store = DynamicStore(data / 'dynamic')
    doc, digest = store._load(INCIDENT_126_PROBLEM)
    prep = store.latest_preparation(doc)
    if initial:
        prior = next((r for r in state['records'] if r.get('kind') == 'response' and r.get('call') == 127), {})
        failed = state['response'] or {}
        if (state['calls'] != 128 or failed.get('call') != 128 or failed.get('schema_name') != 'SuggestedRubric'
                or failed.get('model') != MODEL_PREPARATION or failed.get('max_output_tokens') != 10000
                or failed.get('output_tokens') != 0
                or prior.get('status') != 'completed' or prior.get('schema_name') != 'PreparationProposal'
                or not prep or prep.status not in {'READY_FOR_REVIEW', 'REVIEW_REQUIRED'}
                or not prep.provenance or not prior.get('response_id')
                or prep.provenance.response_id != prior['response_id']
                or prep.statement_sha256 != model_sha256(doc.statements[-1])):
            raise DemoBudgetError('Incidente 128 ou preparação atual divergente; não reativar versões antigas.')
    return dict(incident_call=128, problem_id=INCIDENT_126_PROBLEM,
        expected_ledger_sha256=state['ledger_sha256'], halt_sha256=state['halt_sha256'],
        document_sha256=digest, document_revision=doc.revision,
        statement_payload_sha256=canonical_sha256(doc.statements[-1].model_dump(mode='json')),
        current_preparation_id=prep.preparation_id if prep else None,
        code_content_sha256=runtime_code_fingerprint(), rubric_schema_version=RUBRIC_SCHEMA_VERSION,
        authorization_scope='existing_teacher_workflows_SPECIALIZED_and_DYNAMIC',
        max_requests=max_requests, starting_calls=state['calls'], starting_reserved_usd=str(state['reserved']),
        cap_usd=str(state['cap_usd']), max_calls=state['max_calls'],
        uncertainty='remote_cause_unconfirmed_no_automatic_retry_or_limit_increase')


def incident_126_origin(halt, response, records, calls):
    """A single incident, not a general permission to retry incomplete responses."""
    previous = next((r for r in records if r.get("kind") == "response"
                     and r.get("call") == 125), {})
    return (calls == 126 and bool(halt) and halt.get("call") == 126
            and halt.get("failure_kind") == "provider_incomplete"
            and previous.get("status") == "completed"
            and previous.get("schema_name") == "PreparationProposal"
            and previous.get("model") == MODEL_PREPARATION
            and isinstance(response, dict) and response.get("call") == 126
            and response.get("status") == "incomplete"
            and response.get("http_status") == 200
            and response.get("schema_name") == "SuggestedRubric"
            and response.get("model") == MODEL_PREPARATION
            and response.get("max_output_tokens") == 10000
            and response.get("incomplete_reason") == "max_output_tokens"
            and type(response.get("output_tokens")) is int and response["output_tokens"] == 0
            and not response.get("refusal")
            and not response.get("provider_error_code") and not response.get("provider_error_type"))


def incident_126_plan(data):
    """Read-only, integrity-checked evidence for later explicit operator consent."""
    from confia_lean_auditor.dynamic.store import DynamicStore
    from confia_lean_auditor.dynamic.models import model_sha256
    from confia_lean_auditor.submissions.integrity import canonical_sha256
    data = Path(data)
    folder = data / "budget-control"
    ledger = folder / "provider-ledger.jsonl"
    if (data.is_symlink() or folder.is_symlink() or ledger.is_symlink()
            or (data / "dynamic").is_symlink() or manual_stop(folder)):
        raise DemoBudgetError("STOP ou armazenamento inválido; recuperação bloqueada.")
    state = read_ledger(ledger.read_bytes())
    if (not state["operational"] or state["pending"] is not None
            or not incident_126_origin(state["halt"], state["response"], state["records"], state["calls"])
            or state["halt_sha256"] in state["authorized_halts"]
            or state["trial"] or state["diagnostic_authorization"] or state["semantic_trial"]
            or state["calls"] + 3 > state["max_calls"]
            or state["reserved"] + Decimal("0.84") > state["cap_usd"]):
        raise DemoBudgetError("Incidente 126 não elegível ou já autorizado; não renovar permissão.")
    store = DynamicStore(data / "dynamic")
    document, digest = store._load(INCIDENT_126_PROBLEM)
    latest = store.latest_preparation(document)
    if not latest or latest.status != "FAILED":
        raise DemoBudgetError("Recuperação 126 exige a preparação atual falha; revise o estado.")
    previous = next(r for r in state["records"] if r.get("kind") == "response" and r.get("call") == 125)
    source = next((p for p in document.preparations
                   if p.status in {"READY_FOR_REVIEW", "REVIEW_REQUIRED"} and p.provenance
                   and previous.get("response_id") and p.provenance.response_id == previous["response_id"]
                   and p.statement_sha256 == model_sha256(document.statements[-1])), None)
    if source is None:
        raise DemoBudgetError("Questão atual não corresponde à preparação da chamada 125.")
    return dict(incident_call=126, problem_id=INCIDENT_126_PROBLEM,
                expected_ledger_sha256=state["ledger_sha256"], halt_sha256=state["halt_sha256"],
                document_sha256=digest, document_revision=document.revision,
                source_preparation_id=source.preparation_id,
                statement_payload_sha256=canonical_sha256(document.statements[-1].model_dump(mode="json")),
                code_content_sha256=runtime_code_fingerprint(), preparation_contract="legacy",
                schemas=list(RUBRIC_TRIAL_SCHEMAS), max_requests=3,
                model=MODEL_PREPARATION, max_output_tokens=10000, reserved_usd="0.84",
                uncertainty="cause_unresolved_no_limit_increase")


def preparation_schema(contract):
    if not isinstance(contract, str) or contract not in PREPARATION_WIRE_SCHEMAS:
        raise DemoBudgetError("Contrato de preparação desconhecido.")
    return PREPARATION_WIRE_SCHEMAS[contract]


def trial_schemas(contract):
    return (preparation_schema(contract), "SuggestedRubric", "SemanticReview")


def event_contract(event):
    contract = event.get("preparation_contract", "legacy")
    preparation_schema(contract)
    return contract


def valid_binding(event):
    return (isinstance(event.get("problem_id"), str)
            and re.fullmatch(r"dyn_[a-f0-9]{32}", event["problem_id"]) is not None
            and all(isinstance(event.get(k), str) and re.fullmatch(r"[a-f0-9]{64}", event[k])
                    for k in ("statement_payload_sha256", "code_content_sha256")))


def trial_origin_allowed(contract, halt, response, trial, records, calls):
    """Explicit new consent, never restore a consumed permission from history."""
    preparation_schema(contract)
    if not halt or halt.get("call", calls) != calls:
        return False
    if trial and (contract == "legacy" or not trial["closed"]):
        return False
    reason = interruption_kind(halt, response)
    if reason == "diagnostic_response_received":
        return any(r.get("kind") == "diagnostic_validated" and r.get("call") == calls
                   for r in records)
    # Only draft-v1 can start a NEW trial after a closed content-validation failure.
    # A response refusal/filter, unknown transport error or successful trial is not
    # silently treated as this case. The incident itself remains in the ledger.
    if contract == "draft-v1" and reason == "content_validation_error":
        response = response or {}
        return (response.get("http_status") == 200 and response.get("status") == "completed"
                and response.get("schema_name") in {"PreparationProposal", "PreparationDraft"}
                and not response.get("refusal") and not response.get("incomplete_reason")
                and not response.get("provider_error_code") and not response.get("provider_error_type"))
    return False


def semantic_incident_allowed(halt, response, calls):
    if (not halt or halt.get("call", calls) != calls
            or interruption_kind(halt, response) != "content_validation_error"
            or not isinstance(response, dict)):
        return False
    return (response.get("http_status") == 200
            and response.get("status") == "completed"
            and response.get("schema_name") in {"PreparationProposal", "PreparationDraft"}
            and not response.get("refusal")
            and not response.get("incomplete_reason")
            and not response.get("provider_error_code")
            and not response.get("provider_error_type"))


def semantic_trial_binding(raw, permit):
    """Tie each paid opinion to the original P5(a) source, not a model decision.

    Semantic B's wire request does not contain a case_id. The first accepted
    request pins exact SHA-256s for the source solution and statement; subsequent
    calls must match them. No prompt content is written to the budget ledger.
    """
    try:
        body = json.loads(raw)
        messages = body["input"]
        payload = json.loads(messages[1]["content"])
        rubric = payload["rubric"]
        criterion = payload["criterion"]
        requirement = payload["evidence_requirement"]
        accepted = payload["accepted_item_evidence"]
        solution, statement = payload["solution"], payload["statement"]
    except (ValueError, TypeError, KeyError, IndexError):
        raise DemoBudgetError("Envelope semântico incompleto; não enviar.") from None
    if (not isinstance(rubric, dict) or rubric.get("problem_id") != SEMANTIC_TRIAL_PROBLEM
            or not isinstance(criterion, dict)
            or not isinstance(criterion.get("id"), str)
            or not criterion["id"].startswith(SEMANTIC_TRIAL_ITEM + ".")
            or not isinstance(requirement, dict)
            or requirement.get("item_id") != SEMANTIC_TRIAL_ITEM
            or not isinstance(accepted, list) or not accepted
            or any(not isinstance(e, dict) or e.get("item_id") != SEMANTIC_TRIAL_ITEM
                   for e in accepted)
            or not isinstance(solution, str) or not solution.strip()
            or not isinstance(statement, str) or not statement.strip()
            or permit.get("problem_id") != SEMANTIC_TRIAL_PROBLEM
            or permit.get("item_id") != SEMANTIC_TRIAL_ITEM):
        raise DemoBudgetError("Requisição fora do Problema 5(a) autorizado.")
    return (hashlib.sha256(solution.encode("utf-8")).hexdigest(),
            hashlib.sha256(statement.encode("utf-8")).hexdigest())


def valid_semantic_opinion(value, request):
    """Only wire integrity: the existing semantic policy remains the scorer."""
    if (not isinstance(value, dict) or set(value) != {"decision", "justification", "quotes"}
            or value["decision"] not in {"met", "not_met", "review"}
            or not isinstance(value["justification"], str)
            or not value["justification"].strip()
            or not isinstance(value["quotes"], list)
            or not isinstance(request, dict)
            or not isinstance(request.get("solution"), str)):
        return False
    quotes = value["quotes"]
    return (all(isinstance(q, str) and bool(q) and q in request["solution"] for q in quotes)
            and (value["decision"] != "met" or bool(quotes)))


def runtime_code_fingerprint():
    paths = sorted((ROOT / "app" / "confia_lean_auditor").rglob("*.py")) + [Path(__file__).resolve()]
    contents = {str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}
    return hashlib.sha256(json.dumps(contents, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def utc():
    return datetime.now(timezone.utc).isoformat()


def manual_stop(folder):
    path = Path(folder) / "STOP"
    return path.exists() or path.is_symlink()


class DemoBudgetError(RuntimeError):
    """Stop inference rather than silently exceeding the demo envelope."""


FAILURE_KINDS = {
    "local_limit", "provider_http_error", "provider_incomplete", "transport_error",
    "content_validation_error", "manual_stop", "request_validation_error",
    "provider_refusal", "provider_response_error", "diagnostic_response_received", "unknown",
    "rubric_trial_response_received", "rubric_trial_complete", "rubric_trial_rejected",
    "semantic_trial_complete", "semantic_trial_rejected",
    'operational_window_exhausted',
}


def technical(value, limit=64):
    """Only bounded technical identifiers, never arbitrary messages."""
    if isinstance(value, str) and len(value) <= limit and re.fullmatch(r"[A-Za-z][A-Za-z0-9_.-]*", value):
        return value
    return None


def selected_metadata(payload, *, http_status=None, request_id=None):
    """Explicit allowlist; no output, input, error.message, headers or raw usage."""
    result = {}
    if type(http_status) is int and 100 <= http_status <= 599:
        result["http_status"] = http_status
    if not isinstance(payload, dict):
        payload = {}
    status = payload.get("status")
    if status in ("completed", "incomplete", "failed", "cancelled", "queued", "in_progress"):
        result["status"] = status
    for key, value, pattern in (
        ("response_id", payload.get("id"), r"resp[-_][A-Za-z0-9_-]{1,128}"),
        ("request_id", request_id, r"(?:req[-_][A-Za-z0-9_-]{1,128}|[a-fA-F0-9]{8}(?:-[a-fA-F0-9]{4}){3}-[a-fA-F0-9]{12})"),
        ("returned_model", payload.get("model"), r"(?:gpt|o[1-9])[A-Za-z0-9_.-]{1,76}"),
    ):
        if isinstance(value, str) and re.fullmatch(pattern, value):
            result[key] = value
    details = payload.get("incomplete_details")
    reason = technical(details.get("reason")) if isinstance(details, dict) else None
    if reason:
        result["incomplete_reason"] = reason
    error = payload.get("error")
    if isinstance(error, dict):
        for name in ("code", "type"):
            value = technical(error.get(name))
            if value:
                result["provider_error_" + name] = value
    usage = payload.get("usage")
    if isinstance(usage, dict):
        for name in ("input_tokens", "output_tokens", "total_tokens"):
            value = usage.get(name)
            if type(value) is int and 0 <= value <= 10**9:
                result[name] = value
        for section, name in (("input_tokens_details", "cached_tokens"),
                              ("output_tokens_details", "reasoning_tokens")):
            details = usage.get(section)
            value = details.get(name) if isinstance(details, dict) else None
            if type(value) is int and 0 <= value <= 10**9:
                result[name] = value
    # Record only presence of refusal, never its text.
    output = payload.get("output")
    if isinstance(output, list) and any(
        isinstance(item, dict) and isinstance(item.get("content"), list) and any(
            isinstance(part, dict) and part.get("type") == "refusal" for part in item["content"])
        for item in output
    ):
        result["refusal"] = True
    return result


def interruption_kind(halt, response):
    if halt and isinstance(halt.get("failure_kind"), str) and halt["failure_kind"] in FAILURE_KINDS:
        return halt["failure_kind"]
    if response:
        status = response.get("http_status")
        if type(status) is int and status >= 300:
            return "provider_http_error"
        if response.get("status") == "incomplete":
            return "provider_incomplete"
    return "unknown"  # Legacy DemoBudgetError is not a diagnosis.


def diagnostic_uncertainty(halt, response):
    kind = interruption_kind(halt, response)
    reason = technical(response.get("incomplete_reason"))
    if (kind not in {"provider_incomplete", "provider_http_error", "provider_response_error", "transport_error", "content_validation_error", "unknown"}
            or response.get("refusal") is True
            or reason in {"content_filter", "refusal", "safety"}
            or response.get("provider_error_code") in {"content_filter", "content_policy_violation", "safety_violation"}):
        raise DemoBudgetError("Interrupção não elegível; não repetir filtragem ou recusa.")
    return kind == "unknown" or (kind == "provider_incomplete" and reason is None)


def read_ledger(raw):
    """Validate old/new append-only history; never infer the provider's reason."""
    if not raw or not raw.endswith(b"\n"):
        raise DemoBudgetError("Ledger vazio ou truncado.")
    lines = raw.splitlines(keepends=True)
    records = [json.loads(line) for line in lines]
    if any(not isinstance(row, dict) for row in records):
        raise DemoBudgetError("Evento inválido.")
    first = records[0]
    if (first.get("kind") != "plan" or first.get("cap_usd") != str(CAP_USD)
            or first.get("max_calls", MAX_CALLS) != MAX_CALLS):
        raise DemoBudgetError("Ledger não reconhecido.")
    calls, reserved, cap, maximum = 0, Decimal(0), CAP_USD, MAX_CALLS
    halt = response = None
    halt_hash = None
    authorizations = set()
    authorization = None
    consumed_diagnostic = None
    validated_diagnostic_calls = set()
    trial = None
    semantic_trial = None
    operational = False
    recovery = None
    pending = None
    interrupted_request = False
    unsuccessful_response = False
    pending_identified = False
    responses = {}
    prefix = hashlib.sha256(lines[0])
    for line, event in zip(lines[1:], records[1:]):
        kind = event.get("kind")
        if kind == "reserved":
            if recovery:
                if (event.get('recovery_authorization_id') != recovery['authorization_id']
                        or calls >= recovery['starting_calls'] + recovery['max_requests']):
                    raise DemoBudgetError('Reserva fora da janela operacional autorizada.')
            if halt:
                if event.get("semantic_trial_authorization_id"):
                    if (not semantic_trial or semantic_trial["closed"]
                            or semantic_trial["awaiting"] is not None
                            or semantic_trial["next"] >= semantic_trial["event"]["max_requests"]
                            or event["semantic_trial_authorization_id"] != semantic_trial["event"]["authorization_id"]
                            or event.get("schema_name") != SEMANTIC_TRIAL_SCHEMA
                            or event.get("group") != "semantic"
                            or event.get("model") != MODEL_SEMANTIC
                            or event.get("max_output_tokens") != 4000
                            or Decimal(str(event.get("reserved_usd", "0"))) != SEMANTIC_TRIAL_RESERVE
                            or not all(isinstance(event.get(k), str)
                                       and re.fullmatch(r"[a-f0-9]{64}", event[k])
                                       for k in ("source_sha256", "statement_sha256"))):
                        raise DemoBudgetError("Reserva semântica fora da autorização.")
                    if semantic_trial["source_sha256"] is None:
                        semantic_trial["source_sha256"] = event["source_sha256"]
                        semantic_trial["statement_sha256"] = event["statement_sha256"]
                    elif (semantic_trial["source_sha256"] != event["source_sha256"]
                          or semantic_trial["statement_sha256"] != event["statement_sha256"]):
                        raise DemoBudgetError("Fonte semântica mudou durante o ensaio.")
                    semantic_trial["next"] += 1
                    semantic_trial["awaiting"] = calls + 1
                elif event.get("trial_authorization_id"):
                    if (not trial or trial["closed"] or trial["awaiting"] is not None
                            or trial["next"] >= 3
                            or event["trial_authorization_id"] != trial["event"]["authorization_id"]
                            or event.get("schema_name") != trial["event"]["schemas"][trial["next"]]
                            or event.get("group") != "preparation"
                            or event.get("model") != MODEL_PREPARATION or event.get("max_output_tokens") != 10000
                            or event.get("reserved_usd") != "0.28"):
                        raise DemoBudgetError("Reserva fora da sequência restrita.")
                    trial["next"] += 1
                    trial["awaiting"] = calls + 1
                else:
                    if ((trial and not trial["closed"]) or not authorization
                            or event.get("diagnostic_authorization_id") != authorization["authorization_id"]):
                        raise DemoBudgetError("Reserva após interrupção sem autorização diagnóstica.")
                    if (event.get("schema_name") != authorization["schema_name"]
                            or event.get("group") != "preparation"):
                        raise DemoBudgetError("Etapa diagnóstica inválida.")
                    if event_contract(authorization) == "draft-v1" and (
                            event.get("model") != MODEL_PREPARATION or event.get("max_output_tokens") != 10000
                            or event.get("reserved_usd") != "0.28"):
                        raise DemoBudgetError("Reserva draft divergente do contrato autorizado.")
                    consumed_diagnostic = dict(event=authorization, call=calls + 1)
                    authorization = None  # A reserved call consumes the permit even after a crash.
            elif event.get("diagnostic_authorization_id") or event.get("semantic_trial_authorization_id"):
                raise DemoBudgetError("Autorização especial sem interrupção.")
            value = event.get("reserved_usd")
            if not isinstance(value, str) or not re.fullmatch(r"[0-9]+(?:\.[0-9]{1,8})?", value):
                raise DemoBudgetError("Reserva inválida.")
            amount = Decimal(value)
            calls += 1
            reserved += amount
            if amount <= 0 or calls > maximum or reserved > cap:
                raise DemoBudgetError("Histórico excede orçamento autorizado.")
            if "call" in event and (type(event["call"]) is not int or event["call"] != calls):
                raise DemoBudgetError("Sequência de chamadas inválida.")
            if "cumulative_reserved_usd" in event and event["cumulative_reserved_usd"] != str(reserved):
                # Historical decimal spellings may have different precision.
                if Decimal(event["cumulative_reserved_usd"]) != reserved:
                    raise DemoBudgetError("Acumulado divergente.")
            if pending is not None and pending_identified:
                interrupted_request = True
            pending = calls
            pending_identified = "call" in event
        elif kind == "response":
            if pending is None or ("call" in event and event["call"] != pending):
                raise DemoBudgetError("Resposta sem reserva correspondente.")
            response = event
            responses[calls] = event
            http_status = event.get("http_status")
            if (event.get("status") != "completed"
                    or type(http_status) is int and http_status >= 300):
                unsuccessful_response = True
            pending = None
        elif kind == "halted":
            halt, halt_hash = event, hashlib.sha256(line).hexdigest()
            response = responses.get(event.get("call", calls))
            authorization = None
            pending = None
            if semantic_trial:
                if event.get("failure_kind") == "semantic_trial_complete":
                    if (not semantic_trial["closed"]
                            or semantic_trial["next"] != semantic_trial["event"]["max_requests"]
                            or semantic_trial["awaiting"] is not None
                            or event.get("semantic_trial_authorization_id") != semantic_trial["event"]["authorization_id"]):
                        raise DemoBudgetError("Encerramento semântico inválido.")
                else:
                    semantic_trial["closed"] = True
            if trial:
                if event.get("failure_kind") == "rubric_trial_response_received":
                    if (event.get("trial_authorization_id") != trial["event"]["authorization_id"]
                            or trial["awaiting"] != calls or not response
                            or response.get("status") != "completed" or response.get("http_status") != 200):
                        raise DemoBudgetError("Pausa de ensaio sem resposta válida.")
                elif event.get("failure_kind") == "rubric_trial_complete":
                    if not trial["closed"] or trial["next"] != 3 or trial["awaiting"] is not None:
                        raise DemoBudgetError("Conclusão de ensaio inválida.")
                else:
                    trial["closed"] = True
        elif kind in {"budget_extension", "dynamic_budget_extension"}:
            expected = ((CAP_USD, EXTENDED_CAP_USD, EXTENDED_MAX_CALLS) if kind == "budget_extension"
                        else (EXTENDED_CAP_USD, DYNAMIC_CAP_USD, DYNAMIC_MAX_CALLS))
            if (halt or cap != expected[0] or event.get("cap_usd") != str(expected[1])
                    or event.get("max_calls") != expected[2]
                    or (kind == "dynamic_budget_extension" and event.get("previous_cap_usd") != str(EXTENDED_CAP_USD))):
                raise DemoBudgetError("Extensão do ledger inválida ou fora de ordem.")
            cap, maximum = expected[1:]
        elif kind == "operational_authorized":
            # Explicit migration from the CLOSED P5(a) trial to normal operation.
            # Validate the append-only ledger prefix before accepting the new phase.
            if (operational or cap != DYNAMIC_CAP_USD or maximum != DYNAMIC_MAX_CALLS
                    or not halt or not halt_hash or pending is not None
                    or halt.get("call", calls) != calls
                    or interruption_kind(halt, response) != "semantic_trial_complete"
                    or not semantic_trial or not semantic_trial["closed"]
                    or semantic_trial["awaiting"] is not None
                    or (trial and not trial["closed"])
                    or event.get("expected_ledger_sha256") != prefix.hexdigest()
                    or event.get("halt_sha256") != halt_hash
                    or event.get("previous_cap_usd") != str(DYNAMIC_CAP_USD)
                    or event.get("cap_usd") != str(OPERATIONAL_CAP_USD)
                    or type(event.get("max_calls")) is not int
                    or event["max_calls"] != OPERATIONAL_MAX_CALLS
                    or not re.fullmatch(r"[a-f0-9]{64}", str(event.get("authorization_id", "")))
                    or calls >= OPERATIONAL_MAX_CALLS or reserved >= OPERATIONAL_CAP_USD):
                raise DemoBudgetError("Autorização operacional inválida ou divergente do histórico.")
            operational = True
            cap, maximum = OPERATIONAL_CAP_USD, OPERATIONAL_MAX_CALLS
            # The old trial is preserved as history, but no longer gates new work.
            halt = halt_hash = response = None
            semantic_trial = trial = authorization = None
            interrupted_request = unsuccessful_response = False
        elif kind == 'operational_recovery_authorized':
            if (not operational or pending is not None
                    or not recoverable_operation(halt, response, recovery)
                    or (trial and not trial['closed']) or (semantic_trial and not semantic_trial['closed'])
                    or authorization or not valid_binding(event)
                    or event.get('expected_ledger_sha256') != prefix.hexdigest()
                    or event.get('halt_sha256') != halt_hash
                    or event.get('incident_call') != 128 or event.get('problem_id') != INCIDENT_126_PROBLEM
                    or event.get('rubric_schema_version') != 'SuggestedRubric.v2'
                    or event.get('authorization_scope') != 'existing_teacher_workflows_SPECIALIZED_and_DYNAMIC'
                    or event.get('uncertainty') != 'remote_cause_unconfirmed_no_automatic_retry_or_limit_increase'
                    or event.get('starting_calls') != calls or event.get('starting_reserved_usd') != str(reserved)
                    or event.get('cap_usd') != str(cap) or event.get('max_calls') != maximum
                    or type(event.get('max_requests')) is not int or not 1 <= event['max_requests'] <= RECOVERY_MAX_REQUESTS
                    or calls + event['max_requests'] > maximum
                    or reserved + Decimal('0.29') * event['max_requests'] > cap
                    or not re.fullmatch(r'[a-f0-9]{64}', str(event.get('authorization_id', '')))
                    or (recovery is None and (calls != 128 or not response or response.get('schema_name') != 'SuggestedRubric'))):
                raise DemoBudgetError('Retomada operacional inválida ou divergente do histórico.')
            recovery = event
            if halt_hash:
                authorizations.add(halt_hash)
            halt = halt_hash = response = None
            trial = semantic_trial = authorization = None
            interrupted_request = unsuccessful_response = False
        elif kind == "diagnostic_authorized":
            contract = event_contract(event)
            if (not halt or not halt_hash or halt_hash in authorizations
                    or (trial and (contract == "legacy" or not trial["closed"]))
                    or event.get("halt_sha256") != halt_hash
                    or event.get("expected_ledger_sha256") != prefix.hexdigest()
                    or event.get("schema_name") != preparation_schema(contract)
                    or contract == "draft-v1" and not valid_binding(event)
                    or type(event.get("max_requests")) is not int or event["max_requests"] != 1
                    or not re.fullmatch(r"[a-f0-9]{64}", str(event.get("authorization_id", "")))):
                raise DemoBudgetError("Autorização diagnóstica inválida.")
            unknown = diagnostic_uncertainty(halt, response or {})
            if (event.get("unknown_reason") is not unknown
                    or type(event.get("acknowledged_unknown_reason")) is not bool
                    or unknown and event["acknowledged_unknown_reason"] is not True):
                raise DemoBudgetError("Reconhecimento de incerteza inválido.")
            authorizations.add(halt_hash)
            authorization = event
        elif kind == "semantic_trial_authorized":
            max_requests = event.get("max_requests")
            if (semantic_trial or not halt or not halt_hash
                    or halt.get("call", calls) != calls or pending is not None
                    or not semantic_incident_allowed(halt, response, calls)
                    or (trial and not trial["closed"])
                    or event.get("expected_ledger_sha256") != prefix.hexdigest()
                    or event.get("halt_sha256") != halt_hash
                    or halt_hash in authorizations
                    or event.get("schema_name") != SEMANTIC_TRIAL_SCHEMA
                    or event.get("model") != MODEL_SEMANTIC
                    or event.get("problem_id") != SEMANTIC_TRIAL_PROBLEM
                    or event.get("item_id") != SEMANTIC_TRIAL_ITEM
                    or type(max_requests) is not int
                    or not 1 <= max_requests <= SEMANTIC_TRIAL_MAX_REQUESTS
                    or event.get("max_output_tokens") != 4000
                    or event.get("reserved_usd") != str(SEMANTIC_TRIAL_RESERVE)
                    or not re.fullmatch(r"[a-f0-9]{64}", str(event.get("authorization_id", "")))
                    or not re.fullmatch(r"[a-f0-9]{64}", str(event.get("code_content_sha256", "")))
                    or calls + max_requests > maximum
                    or reserved + SEMANTIC_TRIAL_RESERVE * max_requests > cap):
                raise DemoBudgetError("Autorização semântica restrita inválida.")
            semantic_trial = dict(event=event, next=0, awaiting=None, closed=False,
                                  source_sha256=None, statement_sha256=None)
            authorizations.add(halt_hash)
        elif kind == "semantic_trial_validated":
            if (not semantic_trial or semantic_trial["closed"]
                    or semantic_trial["awaiting"] != calls
                    or event.get("call") != calls
                    or event.get("schema_name") != SEMANTIC_TRIAL_SCHEMA
                    or event.get("semantic_trial_authorization_id") != semantic_trial["event"]["authorization_id"]
                    or not response or response.get("status") != "completed"
                    or response.get("http_status") != 200
                    or response.get("schema_name") != SEMANTIC_TRIAL_SCHEMA):
                raise DemoBudgetError("Validação semântica sem resposta correspondente.")
            semantic_trial["awaiting"] = None
            if semantic_trial["next"] == semantic_trial["event"]["max_requests"]:
                semantic_trial["closed"] = True
        elif kind in {"rubric_trial_authorized", "incident_126_authorized"}:
            contract = event_contract(event)
            recovery126 = kind == "incident_126_authorized"
            origin_allowed = (incident_126_origin(halt, response, records[:records.index(event)], calls)
                              if recovery126 else trial_origin_allowed(contract, halt, response, trial,
                                                                   records[:records.index(event)], calls))
            if recovery126 and (not operational or trial or authorization or semantic_trial
                    or contract != "legacy" or event.get("incident_call") != 126
                    or event.get("problem_id") != INCIDENT_126_PROBLEM
                    or not re.fullmatch(r"[a-f0-9]{64}", str(event.get("document_sha256", "")))
                    or not re.fullmatch(r"dprep_[a-f0-9]{32}", str(event.get("source_preparation_id", "")))
                    or type(event.get("document_revision")) is not int or event["document_revision"] < 1
                    or event.get("model") != MODEL_PREPARATION
                    or event.get("max_output_tokens") != 10000 or event.get("reserved_usd") != "0.84"
                    or event.get("uncertainty") != "cause_unresolved_no_limit_increase"):
                raise DemoBudgetError("Autorização do incidente 126 inválida.")
            if (not halt or pending is not None
                    or not origin_allowed
                    or event.get("expected_ledger_sha256") != prefix.hexdigest()
                    or event.get("halt_sha256") != halt_hash or halt_hash in authorizations
                    or event.get("schemas") != list(trial_schemas(contract))
                    or type(event.get("max_requests")) is not int or event["max_requests"] != 3
                    or not re.fullmatch(r"dyn_[a-f0-9]{32}", str(event.get("problem_id", "")))
                    or any(not re.fullmatch(r"[a-f0-9]{64}", str(event.get(k, "")))
                           for k in ("authorization_id", "statement_payload_sha256", "code_content_sha256"))
                    or calls + 3 > maximum or reserved + Decimal("0.84") > cap):
                raise DemoBudgetError("Autorização de ensaio restrito inválida.")
            trial = dict(event=event, next=0, awaiting=None, closed=False)
            authorizations.add(halt_hash)
        elif kind == "rubric_trial_validated":
            if (not trial or trial["closed"] or trial["awaiting"] != calls
                    or event.get("call") != calls
                    or event.get("trial_authorization_id") != trial["event"]["authorization_id"]
                    or event.get("schema_name") != trial["event"]["schemas"][trial["next"]-1]
                    or not response or response.get("status") != "completed"
                    or response.get("schema_name") != event.get("schema_name")
                    or interruption_kind(halt, response) != "rubric_trial_response_received"):
                raise DemoBudgetError("Validação de ensaio sem resposta correspondente.")
            trial["awaiting"] = None
            if trial["next"] == 3:
                trial["closed"] = True
        elif kind == "diagnostic_validated":
            if event.get("call") != calls or not halt:
                raise DemoBudgetError("Validação diagnóstica inválida.")
            if event.get("schema_name") == "PreparationDraft":
                if (not consumed_diagnostic or consumed_diagnostic["call"] != calls
                        or calls in validated_diagnostic_calls
                        or consumed_diagnostic["event"]["schema_name"] != "PreparationDraft"
                        or event.get("diagnostic_authorization_id") != consumed_diagnostic["event"]["authorization_id"]
                        or not response or response.get("status") != "completed"
                        or response.get("http_status") != 200 or response.get("schema_name") != "PreparationDraft"
                        or halt.get("failure_kind") != "diagnostic_response_received"
                        or halt.get("diagnostic_authorization_id") != event.get("diagnostic_authorization_id")):
                    raise DemoBudgetError("Validação draft sem chamada diagnóstica correspondente.")
                validated_diagnostic_calls.add(calls)
            elif event.get("schema_name") != "PreparationProposal":
                raise DemoBudgetError("Schema de validação diagnóstica desconhecido.")
        else:
            raise DemoBudgetError("Tipo de evento desconhecido.")
        prefix.update(line)
    return dict(records=records, calls=calls, reserved=reserved, cap_usd=cap,
                max_calls=maximum, halted=halt is not None or (pending is not None and pending_identified) or interrupted_request or unsuccessful_response,
                halt=halt, halt_sha256=halt_hash, response=response,
                authorized_halts=authorizations, pending=pending, trial=trial,
                diagnostic_authorization=authorization, semantic_trial=semantic_trial,
                operational=operational, recovery=recovery,
                ledger_sha256=hashlib.sha256(raw).hexdigest())


class LiveBudget:
    def __init__(self, folder, *, authorize_extension=False, authorize_dynamic_run=False,
                 authorize_operational=False, expected_ledger_sha256=None,
                 expected_halt_sha256=None):
        self.folder = Path(folder)
        self.folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.ledger = self.folder / "provider-ledger.jsonl"
        self.lock = threading.Lock()
        self._local = threading.local()
        self._ledger_fd = None
        self._diagnostic_id = None  # Never restored merely by restarting.
        self._trial_id = None  # Restart fails closed; the ledger never resets step counts.
        self._semantic_id = None  # One local session, never restored by restart.
        self._recovery_id = None
        if sum(bool(v) for v in (authorize_extension, authorize_dynamic_run, authorize_operational)) > 1:
            raise DemoBudgetError("Autorize uma única fase de orçamento por inicialização.")
        if self.folder.is_symlink() or self.ledger.is_symlink():
            raise DemoBudgetError("Armazenamento inválido.")
        if not self.ledger.exists():
            try:
                fd = os.open(str(self.ledger), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            except FileExistsError:
                pass
            else:
                with os.fdopen(fd, "w") as out:
                    out.write(json.dumps(dict(kind="plan", at=utc(), cap_usd=str(CAP_USD),
                        max_calls=MAX_CALLS, semantic_model=MODEL_SEMANTIC,
                        preparation_model=MODEL_PREPARATION,
                        reservation_basis="project-historical-2026-11-not-a-billing-cap")) + "\n")
                    out.flush()
                    os.fsync(out.fileno())
        with self._history_lock():
            state = self._state()
            self.calls, self.reserved = state["calls"], state["reserved"]
            self.cap_usd, self.max_calls = state["cap_usd"], state["max_calls"]
            self.halted = state["halted"] or state['recovery'] is not None
            self.operational = state["operational"]
            self.ledger_sha256 = state["ledger_sha256"]
            if authorize_operational:
                if (self.operational or not self.halted
                        or self.cap_usd != DYNAMIC_CAP_USD
                        or self.max_calls != DYNAMIC_MAX_CALLS
                        or state["pending"] is not None
                        or not state["halt"]
                        or state["halt"].get("failure_kind") != "semantic_trial_complete"
                        or not state["semantic_trial"] or not state["semantic_trial"]["closed"]
                        or (state["trial"] and not state["trial"]["closed"])
                        or manual_stop(self.folder)
                        or not expected_ledger_sha256 or not expected_halt_sha256
                        or state["ledger_sha256"] != expected_ledger_sha256
                        or state["halt_sha256"] != expected_halt_sha256):
                    raise DemoBudgetError("Estado LIVE divergente; não alterar orçamento.")
                self.record(kind="operational_authorized", authorization_id=secrets.token_hex(32),
                            expected_ledger_sha256=expected_ledger_sha256,
                            halt_sha256=expected_halt_sha256,
                            previous_cap_usd=str(DYNAMIC_CAP_USD),
                            cap_usd=str(OPERATIONAL_CAP_USD), max_calls=OPERATIONAL_MAX_CALLS,
                            reason="explicit_operator_reference_live_activation")
                # Verify the complete new history before opening any paid call.
                verified = self._state()
                if not verified["operational"] or verified["halted"]:
                    raise DemoBudgetError("Registro de autorização operacional não validado.")
                self.cap_usd, self.max_calls = verified["cap_usd"], verified["max_calls"]
                self.halted, self.operational = False, True
            if authorize_extension and self.cap_usd == CAP_USD:
                if self.halted or manual_stop(self.folder):
                    raise DemoBudgetError("Ensaio interrompido: revise a causa antes de autorizar mais chamadas.")
                self.record(kind="budget_extension", cap_usd=str(EXTENDED_CAP_USD),
                            max_calls=EXTENDED_MAX_CALLS, reason="explicit_operator_cli_authorization")
                self.cap_usd, self.max_calls = EXTENDED_CAP_USD, EXTENDED_MAX_CALLS
            if authorize_dynamic_run and self.cap_usd != DYNAMIC_CAP_USD:
                if self.cap_usd != EXTENDED_CAP_USD or self.max_calls != EXTENDED_MAX_CALLS:
                    raise DemoBudgetError("Fase DYNAMIC exige a extensão anterior (100 chamadas / US$ 25).")
                if self.halted or manual_stop(self.folder):
                    raise DemoBudgetError("Ensaio interrompido: diagnostique antes de autorizar a fase DYNAMIC.")
                self.record(kind="dynamic_budget_extension", cap_usd=str(DYNAMIC_CAP_USD),
                            max_calls=DYNAMIC_MAX_CALLS, previous_cap_usd=str(EXTENDED_CAP_USD),
                            reason="explicit_operator_dynamic_validation")
                self.cap_usd, self.max_calls = DYNAMIC_CAP_USD, DYNAMIC_MAX_CALLS

    @contextmanager
    def _history_lock(self):
        # Cooperating launchers serialize CAS, reservation and transport. O_NOFOLLOW
        # also rejects substitution of the ledger with a symbolic link.
        fd = os.open(str(self.ledger), os.O_RDWR | os.O_APPEND | os.O_NOFOLLOW)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX)
            self._ledger_fd = fd
            yield
        finally:
            self._ledger_fd = None
            fcntl.flock(fd, fcntl.LOCK_UN)
            os.close(fd)

    def _state(self):
        try:
            return read_ledger(self.ledger.read_bytes())
        except (ValueError, TypeError, KeyError, OSError, ArithmeticError):
            raise DemoBudgetError("Histórico inválido; nenhuma autorização ou chamada permitida.") from None

    def _unchanged(self):
        opened, current = os.fstat(self._ledger_fd), self.ledger.stat()
        if ((opened.st_dev, opened.st_ino) != (current.st_dev, current.st_ino)
                or hashlib.sha256(self.ledger.read_bytes()).hexdigest() != self.ledger_sha256):
            self.halted = True
            self._diagnostic_id = None
            self._trial_id = None
            self._semantic_id = None
            raise DemoBudgetError("Ledger mudou; reinicie o diagnóstico sem alterar o histórico.")

    def record(self, **fields):
        if self._ledger_fd is None:
            with self._history_lock():
                self._append(fields)
        else:
            self._append(fields)

    def _append(self, fields):
        data = (json.dumps(dict(at=utc(), **fields), ensure_ascii=False, sort_keys=True) + "\n").encode()
        with os.fdopen(os.dup(self._ledger_fd), "ab") as out:
            out.write(data)
            out.flush()
            os.fsync(out.fileno())
        self.ledger_sha256 = hashlib.sha256(self.ledger.read_bytes()).hexdigest()

    def authorize_preparation_diagnostic(self, *, expected_ledger_sha256, expected_halt_sha256,
                                         acknowledge_unknown_reason=False, preparation_contract="legacy",
                                         problem_id=None, statement_payload_sha256=None):
        schema = preparation_schema(preparation_contract)
        binding = {}
        if preparation_contract == "draft-v1":
            binding = dict(preparation_contract=preparation_contract, problem_id=problem_id,
                           statement_payload_sha256=statement_payload_sha256,
                           code_content_sha256=runtime_code_fingerprint())
            if not valid_binding(binding):
                raise DemoBudgetError("Diagnóstico draft exige vínculo da questão, enunciado e código.")
        with self.lock, self._history_lock():
            self._unchanged()
            state = self._state()
            if (state["ledger_sha256"] != expected_ledger_sha256
                    or state["halt_sha256"] != expected_halt_sha256 or not state["halt"]
                    or state["pending"] is not None
                    or state["halt"].get("call", state["calls"]) != state["calls"]):
                raise DemoBudgetError("A interrupção ou o ledger não corresponde à autorização.")
            if manual_stop(self.folder):
                raise DemoBudgetError("STOP impede autorização diagnóstica.")
            if expected_halt_sha256 in state["authorized_halts"]:
                raise DemoBudgetError("Interrupção já autorizada; reinício não renova a permissão.")
            if state["trial"] and (preparation_contract == "legacy" or not state["trial"]["closed"]):
                raise DemoBudgetError("Ensaio anterior impede esta autorização diagnóstica.")
            response = state["response"] or {}
            unknown = diagnostic_uncertainty(state["halt"], response)
            if unknown and not acknowledge_unknown_reason:
                raise DemoBudgetError("Reconhecimento explícito do motivo desconhecido é obrigatório.")
            reserve = (Decimal(MAX_INPUT_RESERVE)*USD_PER_MILLION[MODEL_PREPARATION][0]
                       + Decimal(10000)*USD_PER_MILLION[MODEL_PREPARATION][1])/Decimal(1000000)
            if self.calls >= self.max_calls or self.reserved + reserve > self.cap_usd:
                raise DemoBudgetError("Orçamento insuficiente; recuperação não aumenta limites.")
            identifier = secrets.token_hex(32)
            self.record(kind="diagnostic_authorized", authorization_id=identifier,
                        expected_ledger_sha256=expected_ledger_sha256, halt_sha256=expected_halt_sha256,
                        schema_name=schema, max_requests=1,
                        unknown_reason=unknown, acknowledged_unknown_reason=bool(acknowledge_unknown_reason),
                        reason="explicit_operator_single_preparation_diagnostic", **binding)
            self._diagnostic_id = identifier
            self.halted = True  # A narrow permit, never an unhalt of the flow.
            return identifier


    def authorize_rubric_trial(self, *, expected_ledger_sha256, expected_halt_sha256,
                               problem_id, statement_payload_sha256, preparation_contract="legacy"):
        schemas = trial_schemas(preparation_contract)
        with self.lock, self._history_lock():
            self._unchanged()
            state = self._state()
            if (state["ledger_sha256"] != expected_ledger_sha256
                    or state["halt_sha256"] != expected_halt_sha256
                    or not trial_origin_allowed(preparation_contract, state["halt"], state["response"],
                                                state["trial"], state["records"], state["calls"])
                    or state["pending"] is not None
                    or expected_halt_sha256 in state["authorized_halts"]):
                raise DemoBudgetError("Ensaio exige novo consentimento vinculado ao diagnóstico concluído.")
            if manual_stop(self.folder) or self.calls + 3 > self.max_calls or self.reserved + Decimal("0.84") > self.cap_usd:
                raise DemoBudgetError("STOP ou saldo insuficiente para o ensaio restrito.")
            if (not re.fullmatch(r"dyn_[a-f0-9]{32}", problem_id)
                    or not re.fullmatch(r"[a-f0-9]{64}", statement_payload_sha256)):
                raise DemoBudgetError("Vínculo da questão inválido.")
            identifier = secrets.token_hex(32)
            self.record(kind="rubric_trial_authorized", authorization_id=identifier,
                        expected_ledger_sha256=expected_ledger_sha256, halt_sha256=expected_halt_sha256,
                        schemas=list(schemas), max_requests=3, problem_id=problem_id,
                        statement_payload_sha256=statement_payload_sha256,
                        code_content_sha256=runtime_code_fingerprint(),
                        reason="explicit_operator_three_schema_trial",
                        **(dict(preparation_contract=preparation_contract) if preparation_contract != "legacy" else {}))
            self._trial_id = identifier
            self.halted = True
            return identifier

    def authorize_incident_126(self, plan):
        """Consume reviewed evidence once; reuse the existing three-stage gate."""
        with self.lock, self._history_lock():
            self._unchanged()
            if plan != incident_126_plan(self.folder.parent):
                raise DemoBudgetError("Plano 126 divergente; releia os dados e solicite novo consentimento.")
            identifier = secrets.token_hex(32)
            event = dict(plan, kind="incident_126_authorized", authorization_id=identifier)
            # Replay before appending, including all cumulative budget constraints.
            read_ledger(self.ledger.read_bytes() + (json.dumps(event) + "\n").encode())
            self.record(**event)
            self._trial_id = identifier
            self.halted = True
            return identifier

    def authorize_operational_recovery(self, plan):
        with self.lock, self._history_lock():
            self._unchanged()
            if plan != operational_recovery_plan(self.folder.parent, plan.get('max_requests')):
                raise DemoBudgetError('Plano divergente; nova revisão e consentimento necessários.')
            event = dict(plan, kind='operational_recovery_authorized', authorization_id=secrets.token_hex(32))
            read_ledger(self.ledger.read_bytes() + (json.dumps(event) + '\n').encode())
            self.record(**event)
            self._recovery_id = event['authorization_id']
            self.halted = False
            return self._recovery_id

    def authorize_specialized_semantic(self, *, expected_ledger_sha256, expected_halt_sha256,
                                      max_requests):
        """Explicit and bounded trial of *existing* Semantic B for TME2026P5(a)."""
        if type(max_requests) is not int or not 1 <= max_requests <= SEMANTIC_TRIAL_MAX_REQUESTS:
            raise DemoBudgetError("Permissão semântica exige entre uma e três chamadas.")
        with self.lock, self._history_lock():
            self._unchanged()
            state = self._state()
            if (state["ledger_sha256"] != expected_ledger_sha256
                    or state["halt_sha256"] != expected_halt_sha256
                    or not state["halt"] or state["halt"].get("call", state["calls"]) != state["calls"]
                    or not semantic_incident_allowed(state["halt"], state["response"], state["calls"])
                    or state["pending"] is not None or state["semantic_trial"]
                    or state["halt_sha256"] in state["authorized_halts"]
                    or (state["trial"] and not state["trial"]["closed"])
                    or manual_stop(self.folder)
                    or self.calls + max_requests > self.max_calls
                    or self.reserved + SEMANTIC_TRIAL_RESERVE * max_requests > self.cap_usd):
                raise DemoBudgetError("Estado ou orçamento incompatível com a autorização P5(a).")
            identifier = secrets.token_hex(32)
            self.record(kind="semantic_trial_authorized", authorization_id=identifier,
                        expected_ledger_sha256=expected_ledger_sha256,
                        halt_sha256=expected_halt_sha256,
                        schema_name=SEMANTIC_TRIAL_SCHEMA, model=MODEL_SEMANTIC,
                        problem_id=SEMANTIC_TRIAL_PROBLEM, item_id=SEMANTIC_TRIAL_ITEM,
                        max_requests=max_requests, max_output_tokens=4000,
                        reserved_usd=str(SEMANTIC_TRIAL_RESERVE),
                        code_content_sha256=runtime_code_fingerprint(),
                        reason="explicit_operator_existing_semantic_b_p5a")
            self._semantic_id = identifier
            self.halted = True  # Authorize an exception, never unhalt other flows.
            return identifier

    def observe_semantic(self, call, provider, request, *, credit=False):
        """Check literal-source wire integrity; never score or change decisions."""
        self._local.semantic = None
        try:
            value = call(provider, request)
            if credit:
                from confia_lean_auditor.dynamic.semantic_credit import assess_credit
                valid = not assess_credit(request, lambda _: value).get('error_type')
            else:
                valid = valid_semantic_opinion(value, request)
            if not valid:
                raise DemoBudgetError("Resposta semântica inválida; interromper.")
            context = self._local.semantic
            if context and context[1]:
                with self.lock, self._history_lock():
                    self._unchanged()
                    state = self._state()
                    window = state["semantic_trial"]
                    if (not window or window["closed"] or window["awaiting"] != context[0]
                            or self._semantic_id != context[1]):
                        raise DemoBudgetError("Janela semântica deixou de ser válida.")
                    self.record(kind="semantic_trial_validated", call=context[0],
                                schema_name=SEMANTIC_TRIAL_SCHEMA,
                                semantic_trial_authorization_id=context[1])
                    if window["next"] == window["event"]["max_requests"]:
                        self._semantic_id = None
                        self.record(kind="halted", call=context[0], error_type="DemoBudgetError",
                                    failure_kind="semantic_trial_complete",
                                    semantic_trial_authorization_id=context[1])
            return value
        except Exception:
            context = self._local.semantic
            if context and (self._semantic_id or context[1] is None):
                with self.lock, self._history_lock():
                    self._unchanged()
                    self.record(kind="halted", call=context[0], error_type="DemoBudgetError",
                                failure_kind="semantic_trial_rejected" if context[1] else 'content_validation_error',
                                **(dict(semantic_trial_authorization_id=context[1]) if context[1] else {}))
                    self._semantic_id = None
                    self.halted = True
            raise
        finally:
            self._local.semantic = None

    def close_rubric_trial(self, *, expected_ledger_sha256, expected_halt_sha256):
        """Explicit operator stop; append only, never restore a reserved call."""
        with self.lock, self._history_lock():
            self._unchanged()
            state = self._state()
            trial = state["trial"]
            if (state["ledger_sha256"] != expected_ledger_sha256
                    or state["halt_sha256"] != expected_halt_sha256 or not trial or trial["closed"]):
                raise DemoBudgetError("Estado divergente ao encerrar ensaio.")
            self._trial_id = None
            self.halted = True
            self.record(kind="halted", call=self.calls, error_type="DemoBudgetError",
                        failure_kind="rubric_trial_rejected", trial_authorization_id=trial["event"]["authorization_id"])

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
        with self.lock, self._history_lock():
            self._unchanged()
            state = self._state()
            if state['pending'] is not None:
                # BaseException/process cancellation can escape the transport
                # handler. Its reservation remains spent even in this process.
                self.halted = True
                self._diagnostic_id = self._trial_id = self._semantic_id = self._recovery_id = None
                raise DemoBudgetError('Inferência anterior sem resposta registrada; não repetir automaticamente.')
            if manual_stop(self.folder):
                self.halted = True
                self._diagnostic_id = None
                self._trial_id = None
                self._semantic_id = None
                self.record(kind="halted", call=self.calls, error_type="DemoBudgetError", failure_kind="manual_stop")
                raise DemoBudgetError("Parada manual; nenhuma requisição enviada.")
            if self.halted and not self._diagnostic_id and not self._trial_id and not self._semantic_id:
                raise DemoBudgetError("Ensaio interrompido; não realizar novas chamadas.")
            failure_kind = "request_validation_error"
            diagnostic_id = self._diagnostic_id
            trial_id = self._trial_id
            semantic_id = self._semantic_id
            try:
                group, model, output, raw = self.classify(request)
                schema = json.loads(raw)["text"]["format"]["name"]
                recovery = self._state()['recovery']
                if recovery:
                    if (self._recovery_id != recovery['authorization_id']
                            or runtime_code_fingerprint() != recovery['code_content_sha256']):
                        raise DemoBudgetError('Sessão ou código diverge da recuperação autorizada.')
                    if self.calls >= recovery['starting_calls'] + recovery['max_requests']:
                        failure_kind = 'operational_window_exhausted'
                        raise DemoBudgetError('Janela consumida; nova autorização explícita necessária.')
                if semantic_id:
                    window = self._state()["semantic_trial"]
                    if (not window or window["closed"] or window["awaiting"] is not None
                            or semantic_id != window["event"]["authorization_id"]
                            or schema != SEMANTIC_TRIAL_SCHEMA or group != "semantic"
                            or runtime_code_fingerprint() != window["event"]["code_content_sha256"]):
                        raise DemoBudgetError("Requisição fora da permissão semântica P5(a).")
                    source_sha, statement_sha = semantic_trial_binding(raw, window["event"])
                    if (window["source_sha256"] is not None
                            and (source_sha != window["source_sha256"]
                                 or statement_sha != window["statement_sha256"])):
                        raise DemoBudgetError("Fonte de avaliação mudou durante o ensaio.")
                if schema == "PreparationDraft" and not (diagnostic_id or trial_id):
                    raise DemoBudgetError("PreparationDraft exige autorização restrita explícita.")
                if diagnostic_id:
                    permit = self._state()["diagnostic_authorization"]
                    if (not permit or permit["authorization_id"] != diagnostic_id
                            or group != "preparation" or schema != permit["schema_name"]):
                        raise DemoBudgetError("Schema diferente do diagnóstico autorizado.")
                    if event_contract(permit) == "draft-v1":
                        statement = json.loads(json.loads(raw)["input"][1]["content"])["statement"]
                        from confia_lean_auditor.submissions.integrity import canonical_sha256
                        if (not isinstance(statement, dict)
                                or statement.get("problem_id") != permit["problem_id"]
                                or canonical_sha256(statement) != permit["statement_payload_sha256"]
                                or runtime_code_fingerprint() != permit["code_content_sha256"]):
                            raise DemoBudgetError("Questão ou código fora do diagnóstico draft autorizado.")
                if trial_id:
                    trial = self._state()["trial"]
                    body = json.loads(raw)
                    statement = json.loads(body["input"][1]["content"])["statement"]
                    from confia_lean_auditor.submissions.integrity import canonical_sha256
                    if (not trial or trial["closed"] or trial["awaiting"] is not None
                            or trial["next"] >= 3 or schema != trial["event"]["schemas"][trial["next"]]
                            or trial_id != trial["event"]["authorization_id"]
                            or statement.get("problem_id") != trial["event"]["problem_id"]
                            or canonical_sha256(statement) != trial["event"]["statement_payload_sha256"]
                            or runtime_code_fingerprint() != trial["event"]["code_content_sha256"]):
                        raise DemoBudgetError("Etapa, questão ou código fora da autorização restrita.")
                    if trial["event"]["kind"] == "incident_126_authorized" and (
                            getattr(self._local, "recovery_payload", None) !=
                            canonical_sha256(json.loads(body["input"][1]["content"]))):
                        raise DemoBudgetError("Recuperação exige validação pelo provider de preparação existente.")
                input_rate, output_rate = USD_PER_MILLION[model]
                reserve = (Decimal(MAX_INPUT_RESERVE)*input_rate + Decimal(output)*output_rate)/Decimal(1000000)
                if self.calls >= self.max_calls or self.reserved + reserve > self.cap_usd:
                    failure_kind = "local_limit"
                    raise DemoBudgetError("Limite de chamadas/reserva atingido.")
                self.calls += 1
                self.reserved += reserve
                self._diagnostic_id = None
                self.record(kind="reserved", call=self.calls, group=group, model=model,
                            schema_name=schema, max_output_tokens=output, reserved_usd=str(reserve),
                            cumulative_reserved_usd=str(self.reserved), request_sha256=hashlib.sha256(raw).hexdigest(),
                            **(dict(recovery_authorization_id=self._recovery_id) if recovery else {}),
                            **(dict(diagnostic_authorization_id=diagnostic_id) if diagnostic_id else {}),
                            **(dict(trial_authorization_id=trial_id) if trial_id else {}),
                            **(dict(semantic_trial_authorization_id=semantic_id, source_sha256=source_sha,
                                    statement_sha256=statement_sha) if semantic_id else {}))
                failure_kind = "transport_error"
                kwargs["follow_redirects"] = False
                response = original(client, request, **kwargs)
                response.read()
                body = response.content
                failure_kind = "content_validation_error"
                try:
                    payload = json.loads(body) if len(body) <= 3*1024*1024 else None
                except (ValueError, UnicodeError):
                    payload = None
                metadata = selected_metadata(payload, http_status=response.status_code,
                    request_id=getattr(response, "headers", {}).get("x-request-id"))
                self.record(kind="response", call=self.calls, group=group, model=model,
                            schema_name=schema, max_output_tokens=output,
                            response_sha256=hashlib.sha256(body).hexdigest(), **metadata)
                if response.status_code >= 300:
                    failure_kind = "provider_http_error"
                    raise DemoBudgetError("Erro HTTP do provedor.")
                if metadata.get("status") == "incomplete":
                    failure_kind = "provider_incomplete"
                    raise DemoBudgetError("Resposta incompleta; motivo somente se registrado pelo provedor.")
                if metadata.get("refusal"):
                    failure_kind = "provider_refusal"
                    raise DemoBudgetError("Recusa do provedor; não repetir automaticamente.")
                if isinstance(payload, dict) and (payload.get("error") or metadata.get("status") in {"failed", "cancelled", "queued", "in_progress"}):
                    failure_kind = "provider_response_error"
                    raise DemoBudgetError("Provedor não concluiu a operação solicitada.")
                if not isinstance(payload, dict) or payload.get("status") != "completed":
                    raise DemoBudgetError("Envelope de resposta inválido.")
                if group == 'semantic':
                    self._local.semantic = (self.calls, semantic_id)
                if group == "preparation":
                    self._local.preparation = (self.calls, schema, diagnostic_id)
                    self._local.trial = trial_id
                if diagnostic_id:
                    # Transport completed, not a statement about schema or mathematics.
                    self.halted = True
                    self.record(kind="halted", call=self.calls, error_type="DemoBudgetError",
                                failure_kind="diagnostic_response_received", diagnostic_authorization_id=diagnostic_id)
                if trial_id:
                    self.record(kind="halted", call=self.calls, error_type="DemoBudgetError",
                                failure_kind="rubric_trial_response_received", trial_authorization_id=trial_id)
                return response
            except Exception as exc:
                self.halted = True
                self._diagnostic_id = None
                self._trial_id = None
                self._semantic_id = None
                error_type = type(exc).__name__ if type(exc).__name__ in {
                    "DemoBudgetError", "TimeoutError", "ReadTimeout", "ConnectTimeout", "ConnectError",
                    "ReadError", "WriteError", "RemoteProtocolError", "JSONDecodeError", "ValueError", "OSError"
                } else "Exception"
                self.record(kind="halted", call=self.calls, error_type=error_type, failure_kind=failure_kind)
                raise DemoBudgetError("Inferência interrompida; consulte o ledger local.") from None

    def observe_preparation(self, generate, provider, operation, payload, response_type):
        """Observe the existing provider's validation; never parse partial output here."""
        self._local.preparation = None
        self._local.trial = None
        self._local.recovery_payload = None
        trial = self._state()["trial"] if self._trial_id else None
        recovery = bool(trial and trial["event"]["kind"] == "incident_126_authorized")
        try:
            if recovery:
                from confia_lean_auditor.submissions.integrity import canonical_sha256
                # Bind rubric/review to the newly generated proposal in this session.
                # A persisted SUPERSEDED proposal never grants a recovery step.
                expected_operations = ("prepare", "rubric", "review_rubric")
                if (trial["closed"] or trial["next"] >= 3
                        or operation != expected_operations[trial["next"]]
                        or response_type.__name__ != trial["event"]["schemas"][trial["next"]]
                        or (operation != "prepare" and
                            canonical_sha256(payload.get("preparation")) !=
                            getattr(self, "_recovery_proposal_sha256", None))
                        or (operation == "review_rubric" and
                            canonical_sha256(payload.get("proposed_rubric")) !=
                            getattr(self, "_recovery_rubric_sha256", None))):
                    # Close the existing trial before allowing any further transport.
                    state = self._state()
                    self.close_rubric_trial(expected_ledger_sha256=state["ledger_sha256"],
                                           expected_halt_sha256=state["halt_sha256"])
                    raise DemoBudgetError("Conteúdo ou operação fora da recuperação 126.")
                self._local.recovery_payload = canonical_sha256(payload)
            result = generate(provider, operation, payload, response_type)
        except BaseException as exc:
            if not recovery and not isinstance(exc, Exception):
                raise
            context = self._local.preparation
            if context:
                with self.lock, self._history_lock():
                    self._unchanged()
                    self.halted = True
                    self._diagnostic_id = None
                    self._trial_id = None
                    self.record(kind="halted", call=context[0], error_type="ProviderFailure",
                                failure_kind=("provider_refusal" if getattr(exc, "code", None) == "PROVIDER_INCOMPLETE_OR_REFUSED"
                                              else "content_validation_error"))
            elif recovery:
                state = self._state()
                if state["trial"] and not state["trial"]["closed"]:
                    self.close_rubric_trial(expected_ledger_sha256=state["ledger_sha256"],
                                           expected_halt_sha256=state["halt_sha256"])
            raise
        else:
            context = self._local.preparation
            if context and context[2]:
                with self.lock, self._history_lock():
                    self._unchanged()
                    self.record(kind="diagnostic_validated", call=context[0], schema_name=context[1],
                                diagnostic_authorization_id=context[2])
            if context and self._local.trial:
                with self.lock, self._history_lock():
                    self._unchanged()
                    trial = self._state()["trial"]
                    if (not trial or trial["closed"] or trial["awaiting"] != context[0]
                            or self._trial_id != self._local.trial):
                        raise DemoBudgetError("Ensaio encerrado antes da validação; não continuar.")
                    # Existing provider schema validation succeeded. No math result
                    # or rubric approval is inferred; operator checks preparation
                    # before explicitly invoking the separate suggestion endpoint.
                    self.record(kind="rubric_trial_validated", call=context[0], schema_name=context[1],
                                trial_authorization_id=self._local.trial)
                    if recovery and operation == "prepare":
                        self._recovery_proposal_sha256 = canonical_sha256(result[0].model_dump(mode="json"))
                    if recovery and operation == "rubric":
                        self._recovery_rubric_sha256 = canonical_sha256(result[0].model_dump(mode="json"))
                    if context[1] == trial["event"]["schemas"][-1]:
                        self._trial_id = None
                        self.record(kind="halted", call=context[0], error_type="DemoBudgetError",
                                    failure_kind="rubric_trial_complete", trial_authorization_id=self._local.trial)
            return result
        finally:
            self._local.preparation = None
            self._local.trial = None
            self._local.recovery_payload = None



def configure(*, offline=False):
    key = os.getenv("OPENAI_API_KEY")
    if not key and not offline:
        raise SystemExit(
            "OPENAI_API_KEY ausente neste terminal. Configure-a localmente; não cole no chat.")
    # Retain the one required secret only, prevent inherited demo/mock toggles.
    safe = {k: os.environ[k] for k in
            ("PATH", "HOME", "TMPDIR", "LANG", "LC_ALL", "TZ") if k in os.environ}
    os.environ.clear()
    os.environ.update(safe)
    if not offline:
        os.environ["OPENAI_API_KEY"] = key
    os.environ.update(
        CONFIA_LEAN_AUDITOR_ROOT=str(ROOT), CONFIA_ENV="development",
        CONFIA_AUTH_ENABLED="1", CONFIA_COOKIE_SECURE="0",
        CONFIA_TME_DEMO_NO_AUTH="0", CONFIA_DYNAMIC_DEMO_ENABLED="0",
        CONFIA_ENABLE_LLM_FORMAL_STEPS="0", CONFIA_TME_SEMANTIC_ENABLED="0",
        CONFIA_DYNAMIC_LLM_ENABLED="0" if offline else "1",
        CONFIA_SEMANTIC_LLM_ENABLED="0" if offline else "1",
        CONFIA_DYNAMIC_POLICY="dynamic-semantic.v1",
        CONFIA_SPECIALIZED_POLICY="semantic-b-minimal.v1",
        CONFIA_DYNAMIC_MODEL=MODEL_PREPARATION,
        CONFIA_SEMANTIC_MODEL=MODEL_SEMANTIC,
        CONFIA_SEMANTIC_REASONING_EFFORT="medium",
    )
    if not DATA.is_dir():
        raise SystemExit("Armazenamento de referência ausente; nenhuma conta ou base será criada.")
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
    if not file.is_file() or not (DATA / "auth" / "users.json").is_file():
        raise SystemExit("Conta de referência ausente; restaure os arquivos existentes, sem recadastrar.")
    credentials = json.loads(file.read_text())
    user = AuthStore(DATA / "auth").authenticate(credentials["login"], credentials["password"])
    if user is None or user.role != Role.TEACHER or user.login != "professor.live":
        raise SystemExit("Identidade docente de referência inválida; nenhuma conta foi alterada.")
    return credentials


def preflight(app, credentials, *, offline=False):
    from fastapi.testclient import TestClient
    with TestClient(app, headers={"Origin": "http://testserver"}) as client:
        if client.post("/auth/login", json=credentials).status_code != 200:
            raise SystemExit("Preflight: login não aprovado.")
        if client.get("/auth/me").json().get("role") != "TEACHER":
            raise SystemExit("Preflight: papel incorreto.")
        caps = client.get("/dynamic/capabilities").json()
        expected = not offline
        if any(bool(caps.get(k)) != expected for k in ("rubric_suggestion_configured", "semantic_evaluation_configured")):
            raise SystemExit("Preflight: providers de rubrica e avaliação não configurados.")
        if client.get("/tme").status_code != 200:
            raise SystemExit("Preflight: interface TME indisponível.")
    print("Preflight local aprovado: autenticação, SPECIALIZED e DYNAMIC; IA "
          + ("desligada." if offline else "configurada."))
    print("Não foram executadas chamadas externas nem validado o modelo remoto.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--serve", action="store_true",
                        help="Executar servidor live com limite de inferências.")
    parser.add_argument("--offline", action="store_true",
                        help="Mesmo armazenamento e conta, sem providers externos nem escrita no ledger.")
    parser.add_argument("--authorize-operational-live", action="store_true",
                        help="Uma única ampliação auditável, do teto cumulativo US$ 35 para US$ 100.")
    parser.add_argument("--authorize-incident-126", metavar="REVIEWED_PLAN_JSON",
                        help="Autorizar uma única recuperação 126: nova preparação, rubrica e revisão; sem elevar limites.")
    parser.add_argument('--recovery-plan', type=int, metavar='MAX_REQUESTS',
                        help='Somente imprimir plano de retomada 128 (1–40 chamadas), sem escrever ou autorizar.')
    parser.add_argument('--authorize-operational-recovery', metavar='REVIEWED_PLAN_JSON',
                        help='Consumir plano explicitamente revisado; janela da sessão, sem aumentar limites globais.')
    parser.add_argument("--port", type=int, default=8890)
    parser.add_argument("--preparation-contract", choices=("legacy", "draft-v1"), default="legacy",
                        help="draft-v1 somente em diagnóstico ou ensaio restrito; não autoriza chamadas por si só.")
    parser.add_argument("--authorize-extended-run", action="store_true",
                        help="Autorizar explicitamente até 100 chamadas e US$ 25 de reserva total, preservando o ledger.")
    parser.add_argument("--authorize-dynamic-run", action="store_true",
                        help="Autorizar a fase DYNAMIC: até 140 chamadas e US$ 35 de reserva TOTAL acumulada (+US$ 10), sem apagar o ledger.")
    parser.add_argument("--authorize-preparation-diagnostic", action="store_true",
                        help="Autorizar só uma PreparationProposal após interrupção, sem aumentar orçamento.")
    parser.add_argument("--authorize-rubric-trial", action="store_true")
    parser.add_argument("--authorize-specialized-semantic", action="store_true",
                        help="Uma janela restrita de até 3 opiniões Semantic B para TME2026P5(a).")
    parser.add_argument("--semantic-max-requests", type=int, choices=(1, 2, 3))
    parser.add_argument("--trial-problem-id")
    parser.add_argument("--trial-statement-sha256")
    parser.add_argument("--expected-ledger-sha256")
    parser.add_argument("--expected-halt-sha256")
    parser.add_argument("--acknowledge-unknown-reason", action="store_true")
    args = parser.parse_args()
    operational_plan = None
    if args.recovery_plan is not None or args.authorize_operational_recovery:
        if (args.offline or args.preparation_contract != 'legacy' or args.authorize_incident_126
                or args.authorize_operational_live or args.authorize_extended_run or args.authorize_dynamic_run
                or args.authorize_preparation_diagnostic or args.authorize_rubric_trial
                or args.authorize_specialized_semantic or args.semantic_max_requests is not None
                or args.trial_problem_id or args.trial_statement_sha256 or args.expected_ledger_sha256
                or args.expected_halt_sha256 or args.acknowledge_unknown_reason
                or args.recovery_plan is not None and (args.serve or args.authorize_operational_recovery)
                or args.authorize_operational_recovery and not args.serve):
            parser.error('Plano somente leitura ou retomada explícita com --serve; não combine autorizações.')
        sys.path.insert(0, str(ROOT / 'app'))
        try:
            if args.recovery_plan is not None:
                print(json.dumps(operational_recovery_plan(DATA, args.recovery_plan), ensure_ascii=False, indent=2))
                return
            operational_plan = json.loads(Path(args.authorize_operational_recovery).read_bytes())
            if not isinstance(operational_plan, dict) or operational_plan != operational_recovery_plan(DATA, operational_plan.get('max_requests')):
                raise DemoBudgetError('Plano divergente.')
        except (OSError, ValueError, DemoBudgetError):
            parser.error('Plano de retomada ausente, inválido ou divergente; nenhuma autorização registrada.')
    recovery_plan = None
    if args.authorize_incident_126:
        if (not args.serve or args.offline or args.preparation_contract != "legacy"
                or args.authorize_operational_live or args.authorize_extended_run or args.authorize_dynamic_run
                or args.authorize_preparation_diagnostic or args.authorize_rubric_trial
                or args.authorize_specialized_semantic or args.semantic_max_requests is not None
                or args.trial_problem_id or args.trial_statement_sha256
                or args.expected_ledger_sha256 or args.expected_halt_sha256 or args.acknowledge_unknown_reason):
            parser.error("Recuperação 126 exige --serve e plano revisado, sem outras autorizações.")
        sys.path.insert(0, str(ROOT / "app"))
        try:
            recovery_plan = json.loads(Path(args.authorize_incident_126).read_bytes())
            if recovery_plan != incident_126_plan(DATA):
                raise DemoBudgetError("Plano divergente.")
        except (OSError, ValueError, DemoBudgetError):
            parser.error("Plano 126 ausente, inválido ou divergente; nenhuma autorização registrada.")
    if args.offline and (args.authorize_extended_run or args.authorize_dynamic_run
            or args.authorize_preparation_diagnostic or args.authorize_rubric_trial
            or args.authorize_specialized_semantic or args.authorize_operational_live
            or args.preparation_contract != "legacy"):
        parser.error("Modo offline não admite autorizações LIVE nem preparação experimental.")
    if args.authorize_operational_live:
        if (not args.serve or args.offline or args.preparation_contract != "legacy"
                or args.authorize_extended_run or args.authorize_dynamic_run
                or args.authorize_preparation_diagnostic or args.authorize_rubric_trial
                or args.authorize_specialized_semantic or args.semantic_max_requests is not None
                or args.trial_problem_id or args.trial_statement_sha256
                or args.acknowledge_unknown_reason
                or not args.expected_ledger_sha256 or not args.expected_halt_sha256):
            parser.error("Operação LIVE exige hashes atuais e nenhuma autorização experimental.")
    if args.authorize_specialized_semantic:
        if (not args.serve or args.preparation_contract != "legacy"
                or args.authorize_preparation_diagnostic or args.authorize_rubric_trial
                or args.authorize_extended_run or args.authorize_dynamic_run
                or args.acknowledge_unknown_reason
                or not args.expected_ledger_sha256 or not args.expected_halt_sha256
                or args.semantic_max_requests not in (1, 2, 3)
                or args.trial_problem_id or args.trial_statement_sha256):
            parser.error("Permissão P5(a) exige --serve, hashes e até 3 chamadas, sem outras autorizações.")
    elif args.semantic_max_requests is not None:
        parser.error("Número de chamadas semânticas exige autorização P5(a).")
    if args.preparation_contract == "draft-v1":
        if (not args.serve or (args.authorize_preparation_diagnostic == args.authorize_rubric_trial)
                or args.authorize_extended_run or args.authorize_dynamic_run
                or not args.expected_ledger_sha256 or not args.expected_halt_sha256
                or not args.trial_problem_id or not args.trial_statement_sha256):
            parser.error("draft-v1 exige uma autorização restrita, os hashes e o vínculo da questão.")
    if args.authorize_rubric_trial:
        if (not args.serve or args.authorize_preparation_diagnostic or args.authorize_extended_run
                or args.authorize_dynamic_run or args.acknowledge_unknown_reason
                or not args.expected_ledger_sha256 or not args.expected_halt_sha256
                or not args.trial_problem_id or not args.trial_statement_sha256):
            parser.error("Ensaio exige hashes, questão, enunciado e nenhuma outra autorização.")
    elif (args.trial_problem_id or args.trial_statement_sha256) and not (
            args.preparation_contract == "draft-v1" and args.authorize_preparation_diagnostic):
        parser.error("Vínculo de ensaio sem autorização explícita.")
    if args.authorize_preparation_diagnostic:
        if (not args.serve or args.authorize_extended_run or args.authorize_dynamic_run
                or not args.expected_ledger_sha256 or not args.expected_halt_sha256):
            parser.error("Diagnóstico exige --serve, os dois hashes esperados e nenhuma extensão de orçamento.")
    elif not args.authorize_rubric_trial and not args.authorize_specialized_semantic and not args.authorize_operational_live and (args.expected_ledger_sha256 or args.expected_halt_sha256 or args.acknowledge_unknown_reason):
        parser.error("Hashes e reconhecimento pertencem à autorização diagnóstica explícita.")
    if (args.authorize_extended_run or args.authorize_dynamic_run) and not args.serve:
        parser.error("A extensão precisa ser autorizada junto com --serve.")
    if args.authorize_extended_run and args.authorize_dynamic_run:
        parser.error("Selecione somente uma extensão de orçamento por inicialização.")
    if args.authorize_specialized_semantic or args.authorize_operational_live or args.authorize_incident_126 or operational_plan:
        # Do not consume a one-shot consent if the visual-test server still owns this port.
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
            try:
                probe.bind(("127.0.0.1", args.port))
            except OSError:
                parser.error("Porta ocupada; encerre primeiro o servidor visual, sem consumir autorização.")
    if args.offline:
        configure(offline=True)
    else:
        configure()  # Clears inherited toggles. Only this explicit CLI selection survives.
    os.environ[TEACHER_CONTRACT_ENV] = args.preparation_contract
    creds = account()
    from confia_lean_auditor.main import app
    if not args.serve:
        preflight(app, creds, offline=args.offline)
    if not args.serve:
        return
    if args.offline:
        import httpx
        import uvicorn
        def deny_external(*_args, **_kwargs):
            raise RuntimeError("REFERENCE_OFFLINE: inferência externa não autorizada")
        httpx.HTTPTransport.handle_request = deny_external
        httpx.AsyncHTTPTransport.handle_async_request = deny_external
        print("ConfIA referência OFFLINE: http://127.0.0.1:%s/" % args.port, flush=True)
        print("Conta existente:", creds["login"], "· senha somente no arquivo local-login.json.", flush=True)
        print("Armazenamento:", DATA, flush=True)
        print("Motores existentes; IA desligada. Correções sem nota continuam não concluídas.", flush=True)
        uvicorn.run(app, host="127.0.0.1", port=args.port, workers=1)
        return
    gate = LiveBudget(DATA / "budget-control",
                      authorize_extension=args.authorize_extended_run,
                      authorize_dynamic_run=args.authorize_dynamic_run,
                      authorize_operational=args.authorize_operational_live,
                      expected_ledger_sha256=args.expected_ledger_sha256,
                      expected_halt_sha256=args.expected_halt_sha256)
    if recovery_plan is not None:
        gate.authorize_incident_126(recovery_plan)
    if operational_plan is not None:
        gate.authorize_operational_recovery(operational_plan)
    if args.authorize_preparation_diagnostic:
        gate.authorize_preparation_diagnostic(
            expected_ledger_sha256=args.expected_ledger_sha256,
            expected_halt_sha256=args.expected_halt_sha256,
            acknowledge_unknown_reason=args.acknowledge_unknown_reason,
            preparation_contract=args.preparation_contract, problem_id=args.trial_problem_id,
            statement_payload_sha256=args.trial_statement_sha256)
    if args.authorize_rubric_trial:
        gate.authorize_rubric_trial(expected_ledger_sha256=args.expected_ledger_sha256,
            expected_halt_sha256=args.expected_halt_sha256, problem_id=args.trial_problem_id,
            statement_payload_sha256=args.trial_statement_sha256,
            preparation_contract=args.preparation_contract)
    if args.authorize_specialized_semantic:
        gate.authorize_specialized_semantic(expected_ledger_sha256=args.expected_ledger_sha256,
            expected_halt_sha256=args.expected_halt_sha256,
            max_requests=args.semantic_max_requests)
    import httpx
    import uvicorn
    from confia_lean_auditor.dynamic.provider import OpenAIPreparationProvider
    from confia_lean_auditor.semantic_policy.service import SemanticProvider
    from confia_lean_auditor.dynamic.semantic_credit import DynamicCreditProvider
    semantic_call = SemanticProvider.__call__
    SemanticProvider.__call__ = lambda provider, request: gate.observe_semantic(
        semantic_call, provider, request)
    credit_call = DynamicCreditProvider.__call__
    DynamicCreditProvider.__call__ = lambda provider, request: gate.observe_semantic(
        credit_call, provider, request, credit=True)
    generate = OpenAIPreparationProvider.generate
    OpenAIPreparationProvider.generate = lambda provider, operation, payload, response_type: gate.observe_preparation(
        generate, provider, operation, payload, response_type)
    original = httpx.Client.send
    httpx.Client.send = lambda client, request, **kw: gate.send(original, client, request, **kw)
    print("ConfIA LIVE: http://127.0.0.1:%s/" % args.port, flush=True)
    print("Login:", creds["login"], "Senha disponível somente no arquivo local-login.json.", flush=True)
    print("SPECIALIZED: Lean + Semantic B; DYNAMIC: Grader + Reviewer + Reconciliation.", flush=True)
    print("Preparação DYNAMIC por IA habilitada. Captura manuscrita do percurso direto ainda depende da integração do Luis.", flush=True)
    print("Limite operacional: até", gate.max_calls, "chamadas; reserva máxima US$", gate.cap_usd, flush=True)
    print("Registros de chamadas:", gate.ledger, flush=True)
    if args.authorize_preparation_diagnostic:
        print("DIAGNÓSTICO: somente uma", preparation_schema(args.preparation_contract),
              "; fluxo permanece bloqueado após a resposta. Nenhuma rubrica é aprovada.", flush=True)
    if args.authorize_rubric_trial:
        print("ENSAIO RESTRITO:", " -> ".join(trial_schemas(args.preparation_contract)),
              "; uma chamada por etapa, sem aprovação automática.", flush=True)
    if args.authorize_specialized_semantic:
        print("SEMANTIC B RESTRITO: TME2026P5 item (a);", args.semantic_max_requests,
              "chamadas no máximo. Fonte vinculada na primeira chamada; restantes somente à mesma fonte.", flush=True)
    if args.authorize_incident_126:
        print("RECUPERAÇÃO 126: até 3 chamadas gpt-4.1; nova preparação -> rubrica -> revisão. "
              "Causa de uso zero não resolvida; sem repetição, aumento de limites ou desbloqueio geral.", flush=True)
    elif operational_plan is not None:
        print('RETOMADA AUTORIZADA: até', operational_plan['max_requests'],
              'chamadas nesta sessão; sem repetição automática ou ampliação cumulativa.', flush=True)
    elif gate.halted and not (args.authorize_preparation_diagnostic or args.authorize_rubric_trial
                             or args.authorize_specialized_semantic):
        raise SystemExit('LIVE bloqueado pelo histórico; revisão e autorização operacional necessárias.')
    elif gate.operational:
        print("OPERAÇÃO LIVE: dois motores existentes; reserva cumulativa US$ 100; ledger preservado.", flush=True)
    uvicorn.run(app, host="127.0.0.1", port=args.port, workers=1)


if __name__ == "__main__":
    main()
