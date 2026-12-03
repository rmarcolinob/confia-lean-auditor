#!/usr/bin/env python3
"""Emit curated TME² sample answers for manual LIVE verification, no API calls.

Examples are existing synthetic fixtures, NOT external human evidence.
Use them in the teacher interface. Do not claim independent model validity.
"""
import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
FULL = {
    1: ("a_complete", "b_complete", "c_complete", "d_complete"),
    2: ("a_text_complete", "b_complete", "c_complete"),
    3: ("a_complete", "b_official", "c_complete"),
    4: ("a_complete", "b_official", "c_complete"),
    5: ("a_complete", "b_complete", "c_complete", "d_complete"),
}
PARTIAL = {
    1: "a_only_inverse", 2: "a_pairs_only", 3: "a_answer_only",
    4: "b_partial", 5: "a_list_only",
}
INCORRECT = {
    1: "a_single_arithmetic_error", 2: "b_false_center",
    3: "a_wrong_probability", 4: "a_wrong_perimeter", 5: "a_false_product",
}


def fixture_case(problem, case_id):
    source = ROOT / "tests" / "fixtures" / f"tme2_p{problem}_digital" / "cases.json"
    cases = {entry["id"]: entry for entry in json.loads(source.read_text())}
    if case_id not in cases:
        raise ValueError(f"Fixture unavailable: P{problem} {case_id}")
    return cases[case_id]


def source_items(case):
    return case.get("solution", {case["item"]: case["text"]})


def prepare(problem, kind):
    if kind in {"carry-forward", "carry-forward-invalid"}:
        if problem != 5:
            raise ValueError("O cenário carry-forward somente existe no P5.")
        # Preserve the same complete a/b and erroneous c source in both
        # cases. Only the last item changes: coherent vs incoherent
        # arithmetic in the existing controlled P5 fixture.
        chosen = "d_cf_valid" if kind == "carry-forward" else "d_cf_bad_arithmetic"
        identifiers = ("a_complete", "b_complete", chosen)
    else:
        identifiers = FULL[problem] if kind == "full" else (
            PARTIAL[problem] if kind == "partial" else INCORRECT[problem],)
    items = {}
    for identifier in identifiers:
        case = fixture_case(problem, identifier)
        for key, value in source_items(case).items():
            if not isinstance(value, str):
                text = value.get("text", "")
                if value.get("diagrams"):
                    raise ValueError("Graphical case needs a confirmed image; no synthetic diagram is silently imported.")
            else:
                text = value
            items[key] = text
    if kind in {"full", "carry-forward", "carry-forward-invalid"}:
        return "complete", "\n\n".join(f"[{item}]\n{text}"
                                  for item, text in sorted(items.items()))
    if len(items) != 1:
        raise ValueError("Single-item fixture does not define a unique item.")
    return next(iter(items)), next(iter(items.values()))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--problem", type=int, choices=range(1, 6), required=True)
    parser.add_argument("--kind", choices=("full", "partial", "incorrect", "carry-forward", "carry-forward-invalid"), required=True)
    args = parser.parse_args()
    item, answer = prepare(args.problem, args.kind)
    print(f"P{args.problem} · escolha no ConfIA: " +
          ("Resolução completa" if item == "complete" else f"Item ({item})"),
          file=sys.stderr)
    sys.stdout.write(answer + "\n")


if __name__ == "__main__":
    main()
