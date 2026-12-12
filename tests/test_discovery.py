"""Discovery numbers reconcile with the warehouse, and the generated write-up matches its data."""
import json

import pytest

from analysis import discovery
from analysis.common import REPORTS, ROOT


@pytest.fixture(scope="module")
def result(wh):
    discovery.main()
    return json.loads((REPORTS / "discovery" / "discovery.json").read_text())


def test_segments_cover_every_customer(result, wh):
    rows = result["segments"]
    n = wh.sql("select count(*) from marts.exp_user_metrics where experiment_id = 'EXP-02'").fetchall()[0][0]
    assert sum(r["customers"] for r in rows) == n
    for key in ["share_of_customers", "share_of_dark_days", "share_of_extra_fees", "share_of_dark_days_saved"]:
        assert sum(r[key] for r in rows) == pytest.approx(1.0)


def test_topup_mix_reconciles_with_warehouse(result, wh):
    mix = result["topup_mix"]
    per_arm = dict(wh.sql("""select variant, avg(topups) from marts.exp_user_metrics
                             where experiment_id = 'EXP-02' group by 1""").fetchall())
    fees = dict(wh.sql("""select variant, avg(fees) from marts.exp_user_metrics
                          where experiment_id = 'EXP-02' group by 1""").fetchall())
    for arm in ["control", "treatment"]:
        parts = sum(mix[arm][k] for k in ["dark_small", "dark_normal", "lit_small", "lit_normal"])
        assert parts == pytest.approx(per_arm[arm])
        assert mix[arm]["fees_per_customer"] == pytest.approx(fees[arm])
    # the control arm could not buy fewer than 3 days
    assert mix["control"]["dark_small"] == 0 and mix["control"]["lit_small"] == 0


def test_findings_hold(result):
    by = {r["segment"]: r for r in result["segments"]}
    lit, often = by["Lit all month"], by["Dark 8-27 days"]
    assert lit["dark_days"]["ci_low"] < 0 < lit["dark_days"]["ci_high"]   # no benefit for always-lit customers
    assert lit["fees"]["ci_low"] > 0                                      # but they still cost fees
    assert often["dark_days"]["ci_high"] < 0                               # the often-dark clearly benefit
    assert result["topup_mix"]["share_extra_topups_light_on"] > 0.5      # most extra top-ups were splitting


def test_writeup_matches_data(result):
    md = (ROOT / "docs" / "discovery.md").read_text()
    mix = result["topup_mix"]
    assert f"{mix['net_extra_topups_light_on']:.2f}" in md
    for r in result["segments"]:
        assert f"| {r['segment']} | {r['customers']:,} |" in md
