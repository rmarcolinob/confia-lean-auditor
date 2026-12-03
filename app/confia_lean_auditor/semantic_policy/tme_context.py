"""Literal accepted-item context for the minimal fallback, never mathematical facts."""
import hashlib
import re
from types import SimpleNamespace

from confia_lean_auditor.student_claims.evidence_units import evidence_units
from confia_lean_auditor.student_claims.sufficiency_requirements import requirements


def accepted_contexts(bridge, solution, items):
    if items is None:
        return {}
    texts = {k: v if isinstance(v, str) else v.get('text', '') for k, v in items.items()}
    # Same explicit item framing used by collect_digital_items. Bind the supplied
    # mapping to the auditor's input, without running extraction/checkers again.
    framed = ''.join(f'[{k}]\n{texts[k]}\n\n' for k in 'abcd' if k in texts)
    if hashlib.sha256(framed.encode()).hexdigest() != bridge.auditor.source_sha256:
        raise ValueError('TME_ITEM_CONTEXT_SOURCE_MISMATCH')
    contexts = {}
    for item, text in texts.items():
        bindings = []
        units = [SimpleNamespace(exact_text=text)] if text.strip() and text in solution else evidence_units(text)
        for unit in units:
            literal = unit.exact_text
            start = 0
            occurrences = []
            while (start := solution.find(literal, start)) >= 0:
                occurrences.append(dict(start=start, end=start+len(literal)))
                start += 1
            if not occurrences:
                raise ValueError('TME_ITEM_CONTEXT_NOT_LITERAL')
            bindings.append(dict(item_id=item, source_text=literal, occurrences=occurrences,
                evidence_id='accepted:' + item + ':' + hashlib.sha256(literal.encode()).hexdigest()))
        if bindings:
            contexts[item] = dict(text=text, bindings=bindings)
    return contexts


def obligation_contexts(config, contexts, obligation_id):
    requirement = next(r for r in requirements(config.problem_id) if r['obligation_id'] == obligation_id)
    target = requirement['item_id']
    if target not in contexts:
        return requirement, []  # Never fill an absent item from another answer.
    allowed = [target, *requirement['authorized_source_items']]
    selected = []
    for item in allowed:
        context = contexts.get(item)
        if not context:
            continue
        # This is full source context for a reviewer, not an extracted positive
        # assertion. Preserve hypotheses, quotations and rejected attempts so the
        # reviewer can judge their role; an extractor's assertion gate would
        # incorrectly hide valid conditional/contradiction proofs here.
        selected.extend(context['bindings'])
    return requirement, selected


_EXPLICIT_ITEM = re.compile(
    r'^\\s*(?:\\[([a-d])\\]|\\(([a-d])\\)|([a-d])\\)|Item\\s+\\(([a-d])\\))\\s*
,
    re.IGNORECASE,
)


def _item_marker(text, item_id):
    match = _EXPLICIT_ITEM.fullmatch(text)
    return bool(match and next(v for v in match.groups() if v).lower() == item_id)


def _labelled_windows(solution, context):
    """Literal header+answer spans; never include the next item or inferred math."""
    item = context['item_id']
    for occurrence in context['occurrences']:
        begin, end = occurrence['start'], occurrence['end']
        start_of_line = solution.rfind('\\n', 0, begin) + 1
        prefix = solution[start_of_line:begin]
        if _item_marker(prefix, item):
            yield solution[start_of_line:end]
        elif not prefix.strip() and start_of_line:
            previous = solution.rfind('\\n', 0, start_of_line-1) + 1
            prior_line = solution[previous:start_of_line].rstrip('\\r\\n')
            if _item_marker(prior_line, item):
                yield solution[previous:end]


def partition_quotes(trace, contexts, original_solution):
    """Scope exact literal quotations to authorized items, including their labels.

    A quote like "[b] 20" is allowed for an item (b) body "20", but a quote
    from (a) is NOT authorized for (b) unless explicitly declared by the pauta.
    Original provider text/offset receipts remain unchanged.
    """
    allowed, rejected = [], []
    for quote in trace.get('quotes', []):
        literal = quote['text']
        authorized = any(
            literal in context['source_text']
            or any(literal in span for span in _labelled_windows(original_solution, context))
            for context in contexts
        )
        (allowed if authorized else rejected).append(quote)
    return allowed, rejected


def quotes_in_context(trace, contexts, original_solution=None):
    """Conservative source-level gate for any caller requiring all quotes."""
    if original_solution is None:
        return all(any(q['text'] in c['source_text'] for c in contexts)
                   for q in trace.get('quotes', []))
    return not partition_quotes(trace, contexts, original_solution)[1]
