"""Read-only demo preparation: no provider, no student data and no grading."""
import runpy
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
demo = runpy.run_path(str(ROOT / "scripts" / "prepare_specialized_five_examples.py"))
prepare = demo["prepare"]
fixture_case = demo["fixture_case"]


def test_p5_carry_forward_preserves_exact_c_d_fixture_and_complete_a_b():
    scope, text = prepare(5, "carry-forward")
    assert scope == "complete"
    expected_a = fixture_case(5, "a_complete")["text"]
    expected_b = fixture_case(5, "b_complete")["text"]
    dependent = fixture_case(5, "d_cf_valid")["solution"]
    assert text == (
        "[a]\n" + expected_a + "\n\n" +
        "[b]\n" + expected_b + "\n\n" +
        "[c]\n" + dependent["c"] + "\n\n" +
        "[d]\n" + dependent["d"]
    )
    assert "threes_count: 673" in text
    assert "cf_adopt_threes: 673" in text
    assert "cf_dependency: sizes_from_adopted_threes" in text
    assert "cf_size_twos: 673+2=675" in text
    assert "cf_size_four: 673+1=674" in text


@pytest.mark.parametrize("problem", [1, 2, 3, 4])
def test_no_carry_forward_demo_is_fabricated_for_other_problems(problem):
    with pytest.raises(ValueError, match="somente existe no P5"):
        prepare(problem, "carry-forward")


@pytest.mark.parametrize("problem", [1, 2, 3, 4, 5])
@pytest.mark.parametrize("kind", ["full", "partial", "incorrect"])
def test_existing_examples_still_prepare_without_new_math(problem, kind):
    item, value = prepare(problem, kind)
    assert isinstance(value, str) and value.strip()
    if kind == "full":
        assert item == "complete"
        assert value.startswith("[a]\n")
    else:
        assert item in "abcd"
