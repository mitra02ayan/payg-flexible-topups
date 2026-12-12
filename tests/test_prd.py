"""Every number quoted in the PRD must match the generated reports and the EXP-02 analysis."""
import json

import pytest

from analysis.common import REPORTS, ROOT, exp02_result

PRD = (ROOT / "docs" / "prd.md").read_text()


@pytest.fixture(scope="module")
def data(wh):
    disc = json.loads((REPORTS / "discovery" / "discovery.json").read_text())
    opts = json.loads((REPORTS / "options" / "options.json").read_text())
    return disc, opts


def quoted(text: str) -> None:
    assert text in PRD, f"PRD should contain: {text!r}"


def test_exp02_numbers():
    m = exp02_result()["metrics"]
    quoted(f"fees rose {m['fees_per_revenue']['cuped']['effect'] * 100:.2f} pts of revenue against a 0.3-pt limit")


def test_discovery_numbers(data):
    disc, _ = data
    seg = {r["segment"]: r for r in disc["segments"]}
    top = [seg["Dark 8-27 days"], seg["Dark all month"]]
    quoted(f"{sum(r['share_of_customers'] for r in top):.0%} of customers (dark 8 or more of the last 28 days) have "
           f"{sum(r['share_of_dark_days'] for r in top):.0%} of all dark days")
    quoted(f"cut dark days by {-seg['Dark 8-27 days']['dark_days']['effect']:.2f} per customer for the often-dark")
    quoted(f"{disc['topup_mix']['share_extra_topups_light_on']:.0%} of the extra top-ups came from customers whose light was still on")
    for name, r in seg.items():
        label = name.replace("-", "–")
        quoted(f"| {label} | {r['share_of_customers']:.0%} | {r['share_of_dark_days']:.0%} |")
    quoted(f"vs +{seg['Lit all month']['fees']['effect']:.1f} under the tested version")


def test_option_numbers(data):
    _, opts = data
    o = opts["options"]
    d = o["D"]["effect"]
    quoted(f"{-d['dark_days']:.3f} fewer dark days per customer ({d['share_of_B_benefit']:.0%} of the tested version's benefit), "
           f"fees +{d['fee_pts']:.2f} pts (inside the guardrail), revenue after fees +{d['net_revenue']:.1f} per customer")
    for k in "BCD":
        e = o[k]["effect"]
        fmt = "**{:+.3f}** | **{:+.2f}** | **{:+.1f}**" if k == "D" else "{:+.3f} | {:+.2f} | {:+.1f}"
        quoted(fmt.format(e["dark_days"], e["fee_pts"], e["net_revenue"]).replace("+-", "-").replace("-", "−"))
    seg = o["D"]["by_segment"]
    quoted(f"**{-seg['Dark 8-27 days']['dark_days']:.2f} fewer dark days**, revenue after fees +{seg['Dark 8-27 days']['net_revenue']:.1f}")
    quoted(f"**{-seg['Dark all month']['dark_days']:.2f} fewer dark days**, revenue after fees +{seg['Dark all month']['net_revenue']:.1f}")
    quoted(f"fees +{seg['Lit all month']['fees']:.1f} per customer")
    habit = opts["sensitivity"]["habit_scale"]["D"]
    quoted(f"(+{habit['0.5']['fee_pts']:.2f} to +{habit['1.5']['fee_pts']:.2f} pts)")
    quoted(f"D's benefit halves if {opts['sensitivity']['wait_share_halving_D_benefit']:.0%} of habit-prone customers do this, "
           f"and disappears at about {opts['sensitivity']['wait_share_erasing_D_benefit']:.0%}")
