#!/usr/bin/env python3
"""Reconstruct incident 125–128 request hashes offline; print metadata only.

Reads the existing ledger/revision chain and a frozen historical output schema.
No OpenAI client, credentials, server, authorization or storage writes. Historical
JSON key order and Decimal patterns matter for byte equality. A mismatch is an
unverified reconstruction, never evidence that the provider saw these bytes.
"""
from datetime import datetime
import hashlib
import json
from pathlib import Path
import runpy
import sys

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / 'artifacts' / 'teacher-direct-live-dec10'
PROBLEM = 'dyn_a7302d5b81ff45fe8ff3deba86efed90'
SCHEMA = ROOT / 'tests' / 'fixtures' / 'suggested_rubric_wire_126_128.json'


def report():
    sys.path.insert(0, str(ROOT / 'app'))
    from confia_lean_auditor.dynamic.store import DynamicStore
    from confia_lean_auditor.dynamic.provider import generation_schema, PROMPTS
    from confia_lean_auditor.dynamic.preparation_models import PreparationProposal
    from confia_lean_auditor.dynamic.models import SuggestedRubric
    from confia_lean_auditor.submissions.integrity import canonical_sha256

    live = runpy.run_path(str(ROOT / 'scripts' / 'run_teacher_direct_live.py'))
    state = live['read_ledger']((DATA / 'budget-control' / 'provider-ledger.jsonl').read_bytes())
    document, document_sha = DynamicStore(DATA / 'dynamic')._load(PROBLEM)
    historical_rubric = json.loads(SCHEMA.read_bytes())
    rows = []
    for call, source_call, operation, typ in (
        (125, 125, 'prepare', PreparationProposal), (126, 125, 'rubric', SuggestedRubric),
        (127, 127, 'prepare', PreparationProposal), (128, 127, 'rubric', SuggestedRubric),
    ):
        reserved = next(r for r in state['records'] if r.get('kind') == 'reserved' and r.get('call') == call)
        response = next(r for r in state['records'] if r.get('kind') == 'response' and r.get('call') == call)
        source = next(r for r in state['records'] if r.get('kind') == 'response' and r.get('call') == source_call)
        prep = next(p for p in document.preparations if p.provenance and p.proposal
                    and p.provenance.response_id == source['response_id'])
        statement = document.statements[prep.statement_version - 1]
        payload = (dict(statement=statement.model_dump(mode='json'), statement_sha256=prep.statement_sha256)
                   if operation == 'prepare' else dict(statement=statement.model_dump(mode='json'),
                       preparation=prep.proposal.model_dump(mode='json'), analysis=prep.analysis.model_dump(mode='json'),
                       max_score=str(statement.max_score), reason=None, previous_rubric=None))
        schema = historical_rubric if operation == 'rubric' else generation_schema(typ.model_json_schema())
        # Order used by the incident transport, distinct from newer SDK ordering.
        body = dict(input=[dict(role='system', content=PROMPTS[operation]),
                           dict(role='user', content=json.dumps(payload, ensure_ascii=False))],
                    max_output_tokens=10000, model='gpt-4.1', store=False,
                    text=dict(format=dict(type='json_schema', name=typ.__name__, strict=True, schema=schema)))
        raw = json.dumps(body, ensure_ascii=False, separators=(',', ':')).encode()
        digest = hashlib.sha256(raw).hexdigest()
        rows.append(dict(call=call, schema=typ.__name__, request_bytes=len(raw),
            reconstructed_sha256=digest, ledger_request_sha256=reserved['request_sha256'],
            exact_match=digest == reserved['request_sha256'],
            schema_sha256=canonical_sha256(schema), schema_bytes=len(json.dumps(schema).encode()),
            prompt_bytes=len(PROMPTS[operation].encode()), payload_bytes=len(body['input'][1]['content'].encode()),
            status=response.get('status'), incomplete_reason=response.get('incomplete_reason'),
            input_tokens=response.get('input_tokens'), output_tokens=response.get('output_tokens'),
            reasoning_tokens=response.get('reasoning_tokens'), total_tokens=response.get('total_tokens'),
            elapsed_seconds=(datetime.fromisoformat(response['at']) - datetime.fromisoformat(reserved['at'])).total_seconds()))
    return dict(reference_commit='4f4dc98', ledger_sha256=state['ledger_sha256'],
                halted=state['halted'], document_revision=document.revision, document_sha256=document_sha,
                reconstruction_assumptions=dict(reason=None, previous_rubric=None),
                all_requests_match=all(r['exact_match'] for r in rows), calls=rows,
                current_rubric_schema_sha256=canonical_sha256(generation_schema(SuggestedRubric.model_json_schema())),
                remote_cause_proven=False)


if __name__ == '__main__':
    print(json.dumps(report(), ensure_ascii=False, indent=2))
