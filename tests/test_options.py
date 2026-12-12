"""Option sizing: the status-quo and tested worlds reproduce the companion's ground truth, and the write-up
matches its data."""
import json

import pytest

from analysis import options
from analysis.common import COMPANION, REPORTS, ROOT


@pytest.fixture(scope="module")
def res(wh):
    options.main()
    return json.loads((REPORTS / "options" / "options.json").read_text())


def test_option_b_reproduces_exp02_true_effect(res):
    """Replaying B must give exactly the EXP-02 true effect the companion simulator recorded."""
    truth = json.loads((COMPANION / "data" / "truth" / "true_effects.json").read_text())["experiments"]["EXP-02"]
    b = res["options"]["B"]["effect"]
    assert b["dark_days"] == pytest.approx(truth["true_effect"]["dark_days_per_user"])
    assert b["topups"] == pytest.approx(truth["true_effect"]["topups_per_user"])
    assert b["revenue"] == pytest.approx(truth["true_effect"]["revenue_per_user"])
    assert b["fee_pts"] / 100 == pytest.approx(truth["true_effect"]["fees_per_revenue"])


def test_rules_behave_as_designed(res):
    o = res["options"]
    assert o["A"]["metrics"]["small_topups_lit_per_customer"] == 0
    assert o["D"]["metrics"]["small_topups_lit_per_customer"] == 0        # rescue: no small top-ups while lit
    assert o["D"]["metrics"]["small_topups_dark_per_customer"] > 0
    assert o["D"]["effect"]["fees"] < o["C"]["effect"]["fees"] < o["B"]["effect"]["fees"]


def test_recommendation_holds(res):
    o = res["options"]
    assert not o["B"]["effect"]["meets_fee_guardrail"] and not o["C"]["effect"]["meets_fee_guardrail"]
    assert o["D"]["effect"]["meets_fee_guardrail"] and o["D"]["effect"]["dark_days"] < 0
    wait = res["sensitivity"]["wait_for_dark"]
    assert wait["0.0"]["dark_days"] == pytest.approx(o["D"]["effect"]["dark_days"])
    assert wait["1.0"]["dark_days"] > wait["0.0"]["dark_days"]           # gaming erodes the benefit


def test_writeup_matches_data(res):
    md = (ROOT / "docs" / "options.md").read_text()
    for k in "BCD":
        e = res["options"][k]["effect"]
        assert f"| {e['dark_days']:+.3f} | {e['topups']:+.2f} | {e['fee_pts']:+.2f} |" in md
