"""Explicit same-line TME item headers: routing only, never a scoring rule."""
from types import SimpleNamespace

import pytest

from confia_lean_auditor.submission_audits.errors import SourceIntegrityError
from confia_lean_auditor.tme.accepted_audit import split_accepted_items


def accepted_source(text: str, *, item_id=None):
    segment = SimpleNamespace(
        segment_id="text:0", page_index=0, order=0, kind="text",
        text=text, latex=None, tme_diagrams=(),
        tme_item_id=item_id,
    )
    return SimpleNamespace(
        problem_id="TME2026P1",
        provenance=SimpleNamespace(
            revision=SimpleNamespace(segments=[segment])
        ),
    )


def test_full_text_with_inline_a_and_empty_other_headers():
    original = "[a] 35\n[b]\n[c]\n[d]\n"
    source = accepted_source(original)
    solution, warnings, locations = split_accepted_items(source)
    assert solution == {"a": "35"}
    assert warnings == []
    assert locations == [dict(item="a", segment_id="text:0", page_index=0)]
    assert source.provenance.revision.segments[0].text == original


@pytest.mark.parametrize("text,answer", [
    ("[a] 35", "35"),
    ("(a) 35", "35"),
    ("a) 35", "35"),
    ("Item (a) 35", "35"),
    ("[a]\n35", "35"),
])
def test_explicit_header_at_start_of_line(text, answer):
    solution, warnings, _ = split_accepted_items(accepted_source(text))
    assert solution == {"a": answer}
    assert not warnings


@pytest.mark.parametrize("text", [
    "35",
    "Resolução: 35",
    "[a]35",
    "Na expressão [a] 35",
])
def test_no_inference_from_unlabelled_or_embedded_text(text):
    solution, warnings, _ = split_accepted_items(accepted_source(text))
    assert solution == {}
    assert warnings


def test_explicit_item_metadata_still_rejects_conflicting_prefix():
    with pytest.raises(SourceIntegrityError):
        split_accepted_items(accepted_source("[b] 35", item_id="a"))


def test_prefixed_headers_do_not_mix_the_students_items():
    source = accepted_source("[a] 35\n[b] 12\n[c]\n[d] 99")
    solution, warnings, locations = split_accepted_items(source)
    assert solution == {"a": "35", "b": "12", "d": "99"}
    assert not warnings
    assert [entry["item"] for entry in locations] == ["a", "b", "d"]
