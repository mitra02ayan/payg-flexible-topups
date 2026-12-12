"""The companion warehouse is built, pinned and matches the EXP-02 numbers quoted in docs/design.md."""
from analysis.common import exp02_result, raw


def test_warehouse_has_expected_volumes(wh):
    counts = dict(wh.sql(f"""
        select 'users', count(*) from '{raw("users")}'
        union all select 'topups', count(*) from '{raw("topups")}'
        union all select 'exp02_customers', count(*) from marts.exp_user_metrics where experiment_id = 'EXP-02'
    """).fetchall())
    assert counts == {"users": 30_000, "topups": 510_869, "exp02_customers": 25_778}


def test_exp02_matches_design_doc(wh):
    m = exp02_result()["metrics"]
    fees, dark = m["fees_per_revenue"]["cuped"], m["dark_days_per_user"]["cuped"]
    topups, revenue = m["topups_per_user"]["cuped"], m["revenue_per_user"]["cuped"]
    assert round(fees["control"] * 100, 2) == 3.84 and round(fees["treatment"] * 100, 2) == 4.34
    assert round(fees["effect"] * 100, 2) == 0.52
    assert round(dark["effect"], 2) == -0.16
    assert round(topups["effect"], 2) == 0.50 and round(topups["relative_effect"] * 100) == 16
    assert round(revenue["effect"]) == -44 and revenue["ci_low"] < 0 < revenue["ci_high"]
