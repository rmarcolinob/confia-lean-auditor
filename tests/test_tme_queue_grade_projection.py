from decimal import Decimal
from types import SimpleNamespace

from confia_lean_auditor.tme.home_summary import (
    case_entry, decision_projection, listing_case, project_case, OperationalIndex,
)


def fake_case():
    return SimpleNamespace(
        case_id="case_" + "a" * 32,
        created_by_user_id="usr-test",
        created_at=__import__("datetime").datetime(2026, 12, 8, tzinfo=__import__("datetime").timezone.utc),
        data_origin="real", demo_sample_groups=[], external_candidate_ref="TESTE-1",
        problem_id="TME2026P5", source_mode="TEXT", submission_id="sub_" + "b" * 32,
        dynamic_context=None, status="DECIDED", exam_submission_id=None,
    )


def decision(final, suggested, item="a", maximum="6"):
    return SimpleNamespace(final_points=Decimal(final), suggested_points=None if suggested is None else Decimal(suggested),
                           max_points=Decimal(maximum), tme_item_id=item)


def test_item_scoped_final_grade_not_confused_with_full_question():
    c = fake_case()
    e = case_entry(c)
    e["decided"] = True
    e["audit"] = {"score": None, "max_score": 20.0, "inconclusive": True}
    e["decision"] = decision_projection(decision("6", "6"))
    row = listing_case(e)
    assert row["operational_status"] == "finalized"
    assert row["final_score"] == 6 and row["final_max_score"] == 6
    assert row["suggested_score"] == 6 and row["max_score"] == 6
    assert row["final_item_id"] == "a"
    assert row["score_adjusted"] is False


def test_adjustment_and_zero_are_not_hidden():
    c = fake_case()
    e = case_entry(c)
    e["decided"] = True
    e["decision"] = decision_projection(decision("0", "2"))
    row = listing_case(e)
    assert row["final_score"] == 0 and row["suggested_score"] == 2
    assert row["score_adjusted"] is True
    e["decision"] = decision_projection(decision("3", None))
    row = listing_case(e)
    assert row["final_score"] == 3 and row["suggested_score"] is None
    assert row["score_adjusted"] is False


def test_missing_decision_never_invents_a_final_grade():
    c = fake_case()
    e = case_entry(c)
    e["audit"] = {"score": None, "max_score": 20.0, "inconclusive": True}
    row = listing_case(e)
    assert row["final_score"] is None and row["suggested_score"] is None


def test_operational_projection_updates_without_reading_math_artifacts(tmp_path):
    c = fake_case()
    idx = OperationalIndex(tmp_path)
    idx.write({"version": 1, "generation": 0, "complete": True, "cases": {c.case_id: case_entry(c)}})
    project_case(c, root=tmp_path, decision=decision("5", "6"))
    rows = idx.listing(c.created_by_user_id, "queue")["items"]
    assert len(rows) == 1
    assert rows[0]["final_score"] == 5 and rows[0]["suggested_score"] == 6
    assert rows[0]["final_item_id"] == "a"
    assert rows[0]["score_adjusted"] is True
