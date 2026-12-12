"""
Option sizing: replay the companion simulator with each candidate top-up rule applied to the whole EXP-02
population, using the same random numbers, so every difference is caused by the rule itself.

  A  status quo        3-day minimum
  B  1-day minimum     the version tested in EXP-02
  C  2-day minimum
  D  rescue top-up     1 day allowed only when the light is already off; 3-day minimum otherwise

These are model-based estimates, not experiment results: they depend on how the simulator assumes customers
react. The sensitivity section varies the two assumptions that matter most.

Writes reports/options/options.json, two charts and docs/options.md (generated).
"""
from __future__ import annotations

import json
import sys

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

from analysis.common import COMPANION, REPORTS, ROOT  # noqa: E402

sys.path.insert(0, str(COMPANION / "simulator"))
import simulate as sim  # noqa: E402

OUT = REPORTS / "options"
GUARDRAIL_FEE_PTS = 0.30   # the fee guardrail EXP-02 was judged against: fees/revenue may rise by at most 0.3 pts
OPTIONS = {
    "A": {"name": "Status quo (3-day minimum)", "policy": None},
    "B": {"name": "1-day minimum (tested in EXP-02)", "policy": {"min_lit": 1, "min_dark": 1}},
    "C": {"name": "2-day minimum", "policy": {"min_lit": 2, "min_dark": 2}},
    "D": {"name": "Rescue top-up (1 day only when dark)", "policy": {"min_lit": 3, "min_dark": 1}},
}
HABIT_SCALES = [0.5, 1.0, 1.5]
WAIT_SHARES = [0.0, 0.1, 0.2, 0.3, 0.5, 0.75, 1.0]
BLUE, GREY, GOOD, BAD = "#257de0", "#9c9c9c", "#008a17", "#ec4647"


# ------------------------------------------------------------------------------------------------
# Simulation
# ------------------------------------------------------------------------------------------------
class Replayer:
    def __init__(self):
        self.seed = int(sim.SIM["seed"])
        self.users = sim.build_users(self.seed)
        self.base = {k: "control" for k in sim.EXPERIMENTS}
        self.start, self.end = sim.WINDOWS["EXP-02"]
        self.status_quo = sim.run_world(self.users, sim.World(modes=dict(self.base)), self.seed)
        self.idx = self.status_quo.assignments["EXP-02"][0]
        # observable segment: dark days in the 28 days before EXP-02 (identical in every world)
        pre = self.status_quo.dark[self.start - 28:self.start][:, self.idx].sum(axis=0)
        self.segment = np.select([pre == 0, pre <= 7, pre <= 27], ["Lit all month", "Dark 1-7 days", "Dark 8-27 days"],
                                 "Dark all month")

    def world(self, policy: dict | None):
        if policy is None:
            return self.status_quo
        return sim.run_world(self.users, sim.World(modes={**self.base, "EXP-02": "treatment"}, topup_policy=policy),
                             self.seed)

    def metrics(self, w, mask: np.ndarray | None = None) -> dict:
        idx = self.idx if mask is None else self.idx[mask]
        tp = sim.topups_frame(w)
        tp = tp[(tp.day >= self.start) & (tp.day <= self.end) & tp.u.isin(idx)]
        n = len(idx)
        lit = tp.before >= tp.day
        revenue, fees = float(tp.amount.sum()), float(tp.fee.sum())
        return {
            "customers": n,
            "dark_days_per_customer": float(w.dark[self.start:self.end + 1][:, idx].sum() / n),
            "topups_per_customer": float(len(tp) / n),
            "small_topups_lit_per_customer": float(((tp.days < 3) & lit).sum() / n),
            "small_topups_dark_per_customer": float(((tp.days < 3) & ~lit).sum() / n),
            "revenue_per_customer": revenue / n,
            "fees_per_customer": fees / n,
            "fees_per_revenue": fees / revenue,
            "net_revenue_per_customer": (revenue - fees) / n,
        }


def effects(m: dict, ref: dict) -> dict:
    return {
        "dark_days": m["dark_days_per_customer"] - ref["dark_days_per_customer"],
        "topups": m["topups_per_customer"] - ref["topups_per_customer"],
        "revenue": m["revenue_per_customer"] - ref["revenue_per_customer"],
        "fees": m["fees_per_customer"] - ref["fees_per_customer"],
        "fee_pts": (m["fees_per_revenue"] - ref["fees_per_revenue"]) * 100,
        "net_revenue": m["net_revenue_per_customer"] - ref["net_revenue_per_customer"],
    }


def run() -> dict:
    r = Replayer()
    ref = r.metrics(r.status_quo)
    worlds = {k: r.world(o["policy"]) for k, o in OPTIONS.items()}
    results = {}
    for k, o in OPTIONS.items():
        m = r.metrics(worlds[k])
        results[k] = {"name": o["name"], "policy": o["policy"], "metrics": m, "effect": effects(m, ref),
                      "by_segment": {}}
        for seg in ["Lit all month", "Dark 1-7 days", "Dark 8-27 days", "Dark all month"]:
            mask = r.segment == seg
            results[k]["by_segment"][seg] = effects(r.metrics(worlds[k], mask), r.metrics(r.status_quo, mask))
    b = results["B"]["effect"]
    for k in OPTIONS:
        e = results[k]["effect"]
        e["share_of_B_benefit"] = e["dark_days"] / b["dark_days"]
        e["share_of_B_extra_fees"] = e["fees"] / b["fees"]
        e["meets_fee_guardrail"] = bool(e["fee_pts"] <= GUARDRAIL_FEE_PTS)

    # Sensitivity 1: how strong is the small-top-up habit?
    habit = {k: {} for k in "BCD"}
    for k in "BCD":
        for h in HABIT_SCALES:
            pol = {**OPTIONS[k]["policy"], "habit_scale": h}
            habit[k][str(h)] = effects(r.metrics(r.world(pol)), ref)
    # Sensitivity 2: do customers game the rescue top-up by letting the light go off on purpose?
    wait = {}
    for g in WAIT_SHARES:
        pol = {**OPTIONS["D"]["policy"], "wait_for_dark": g}
        wait[str(g)] = effects(r.metrics(r.world(pol)), ref)
    d_dark = results["D"]["effect"]["dark_days"]   # negative = fewer dark days
    breakeven = next((g for g in WAIT_SHARES if wait[str(g)]["dark_days"] > d_dark / 2), None)
    no_benefit = next((g for g in WAIT_SHARES if wait[str(g)]["dark_days"] >= 0), None)

    return {"guardrail_fee_pts": GUARDRAIL_FEE_PTS, "status_quo": ref, "options": results,
            "sensitivity": {"habit_scale": habit, "wait_for_dark": wait,
                            "wait_share_halving_D_benefit": breakeven, "wait_share_erasing_D_benefit": no_benefit}}


# ------------------------------------------------------------------------------------------------
# Charts
# ------------------------------------------------------------------------------------------------
def _style(ax):
    ax.spines[["top", "right"]].set_visible(False)
    ax.tick_params(length=0)
    ax.grid(color="#e6e6e6", linewidth=0.8)
    ax.set_axisbelow(True)


def chart_tradeoff(res, path):
    fig, ax = plt.subplots(figsize=(7.5, 4.2))
    ax.axvspan(res["guardrail_fee_pts"], 0.65, color=BAD, alpha=0.06)
    ax.axvline(res["guardrail_fee_pts"], color=BAD, linewidth=1, linestyle="--")
    ax.text(res["guardrail_fee_pts"] + 0.01, 0.005, "fee guardrail\n(+0.3 pts)", color=BAD, fontsize=8, va="bottom")
    for k, o in res["options"].items():
        e = o["effect"]
        color = GREY if k == "A" else (GOOD if e["meets_fee_guardrail"] else BAD)
        ax.plot(e["fee_pts"], -e["dark_days"], "o", color=color, markersize=11, markeredgecolor="white", markeredgewidth=2)
        dx, dy, ha = {"B": (0, -18, "center"), "C": (0, 12, "center")}.get(k, (10, -3, "left"))
        ax.annotate(f"{k}  {o['name']}", (e["fee_pts"], -e["dark_days"]), xytext=(dx, dy), textcoords="offset points",
                    fontsize=8.5, ha=ha)
    ax.set_xlim(-0.03, 0.65)
    ax.set_ylim(-0.01, 0.26)
    ax.set_xlabel("Increase in mobile-money fees (pts of revenue)")
    ax.set_ylabel("Dark days avoided per customer (28 days)")
    ax.set_title("Only the rescue top-up stays inside the fee guardrail", loc="left", fontsize=10.5)
    _style(ax)
    fig.text(0.01, 0.01, "Simulated: each rule applied to all 25,778 EXP-02 customers, same random numbers, vs status quo.",
             fontsize=7.5, color="#666")
    fig.tight_layout(rect=(0, 0.03, 1, 1))
    fig.savefig(path, dpi=160)
    plt.close(fig)


def chart_gaming(res, path):
    wait = res["sensitivity"]["wait_for_dark"]
    g = [float(x) for x in wait]
    dark = [-wait[x]["dark_days"] for x in wait]
    fig, ax = plt.subplots(figsize=(7.5, 3.4))
    ax.axhline(0, color="#555", linewidth=0.8)
    c = -res["options"]["C"]["effect"]["dark_days"]
    ax.axhline(c, color=GREY, linewidth=1, linestyle="--")
    ax.text(g[-1], c + 0.006, "C  2-day minimum (breaks fee guardrail)", ha="right", fontsize=8, color="#555")
    ax.plot(g, dark, "-o", color=BLUE, linewidth=2, markersize=6)
    ax.xaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(1.0, decimals=0))
    ax.set_xlabel("Share of habit-prone customers who wait for the light to go off to buy 1 day")
    ax.set_ylabel("Dark days avoided per customer")
    ax.set_title("The rescue top-up's main risk: customers gaming it", loc="left", fontsize=10.5)
    _style(ax)
    fig.tight_layout()
    fig.savefig(path, dpi=160)
    plt.close(fig)


# ------------------------------------------------------------------------------------------------
# Write-up
# ------------------------------------------------------------------------------------------------
def write_markdown(res, path):
    o = res["options"]
    b, c, d = o["B"]["effect"], o["C"]["effect"], o["D"]["effect"]
    hs = res["sensitivity"]["habit_scale"]
    wait = res["sensitivity"]["wait_for_dark"]
    erase = res["sensitivity"]["wait_share_erasing_D_benefit"]
    seg_d = o["D"]["by_segment"]
    rows = "\n".join(
        f"| {k} | {v['name']} | {v['effect']['dark_days']:+.3f} | {v['effect']['topups']:+.2f} | "
        f"{v['effect']['fee_pts']:+.2f} | {v['effect']['revenue']:+.1f} | {v['effect']['net_revenue']:+.1f} | "
        f"{'yes' if v['effect']['meets_fee_guardrail'] else '**no**'} |" for k, v in o.items() if k != "A")
    habit_rows = "\n".join(
        f"| {k} {o[k]['name']} | " + " | ".join(f"{hs[k][str(h)]['dark_days']:+.3f} / {hs[k][str(h)]['fee_pts']:+.2f}"
                                               for h in HABIT_SCALES) + " |" for k in "BCD")
    wait_rows = "\n".join(f"| {float(g):.0%} | {w['dark_days']:+.3f} | {w['fee_pts']:+.2f} | {w['revenue']:+.1f} |"
                          for g, w in wait.items())
    md = f"""# Option sizing: which version of flexible top-ups to build

*Generated by `analysis/options.py`. Do not edit by hand.*

Each rule is applied to all {o['A']['metrics']['customers']:,} customers in the EXP-02 population for the same 28 days,
using the companion simulator with the same random numbers, and compared with the status quo (A). These are
**model-based estimates**: they show what follows from the assumptions below, not what a live test will find.

## Results

![Trade-off](../reports/options/tradeoff.png)

| Option | Rule | Dark days per customer | Top-ups | Fees (pts of revenue) | Revenue | Revenue after fees | Inside fee guardrail (+{res['guardrail_fee_pts']:.1f} pts)? |
|---|---|---|---|---|---|---|---|
{rows}

- **B, the tested version:** {-b['dark_days']:.3f} fewer dark days, but fees rise {b['fee_pts']:.2f} pts.
- **C, 2-day minimum:** keeps {c['share_of_B_benefit']:.0%} of B's dark-day benefit and cuts the extra fees by {1 - c['share_of_B_extra_fees']:.0%}, but still breaks the guardrail ({c['fee_pts']:+.2f} pts).
- **D, rescue top-up:** keeps **{d['share_of_B_benefit']:.0%} of B's benefit** ({-d['dark_days']:.3f} fewer dark days), cuts the extra fees by **{1 - d['share_of_B_extra_fees']:.0%}** ({d['fee_pts']:+.2f} pts, inside the guardrail), and revenue after fees changes by {d['net_revenue']:+.1f} per customer.

Under D, customers who were lit all month see dark days change by {seg_d['Lit all month']['dark_days']:+.3f} and fees by {seg_d['Lit all month']['fees']:+.1f}; customers dark 8-27 days get {-seg_d['Dark 8-27 days']['dark_days']:.2f} fewer dark days.

## Assumptions and how much they matter

| Assumption | Where it comes from |
|---|---|
| When small top-ups are allowed, some customers switch to them out of habit (more often for customers who struggle to pay) | Calibrated so that option B reproduces the EXP-02 result |
| Under D, a lit customer cannot buy fewer than 3 days, so habit-driven splitting only happens when the light is off | Rule design |
| Prices, reminders and everything else stay the same; effects are measured over 28 days | Scope |
| Nobody games the rule (varied below) | Unknown: the experiment must measure it |

**1. Habit strength** (dark days per customer / fee change in pts, by habit strength relative to EXP-02):

| Option | 0.5x | 1.0x | 1.5x |
|---|---|---|---|
{habit_rows}

**2. Gaming the rescue top-up.** Some customers might let the light go off on purpose to buy a single cheap day.

![Gaming](../reports/options/gaming.png)

| Share of habit-prone customers who wait for dark | Dark days | Fees (pts) | Revenue |
|---|---|---|---|
{wait_rows}

{"D's benefit disappears once about **" + format(float(erase), ".0%") + "** of habit-prone customers wait for the light to go off." if erase is not None else "D keeps a benefit across the whole range tested."}

## Recommendation for the PRD

Build **D, the rescue top-up**, and test it against the status quo. It is the only option inside the fee guardrail.
Its main risk is customers gaming it, so the experiment must measure how often customers go dark and then buy a
single day, and the launch plan needs a kill criterion for it.
"""
    path.write_text(md)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    res = run()
    (OUT / "options.json").write_text(json.dumps(res, indent=2))
    chart_tradeoff(res, OUT / "tradeoff.png")
    chart_gaming(res, OUT / "gaming.png")
    write_markdown(res, ROOT / "docs" / "options.md")
    print(f"{'option':<40} {'dark days':>10} {'fee pts':>8} {'revenue':>8} {'net rev':>8} guardrail")
    for k, o in res["options"].items():
        e = o["effect"]
        print(f"{k} {o['name']:<38} {e['dark_days']:>+10.3f} {e['fee_pts']:>+8.2f} {e['revenue']:>+8.1f} "
              f"{e['net_revenue']:>+8.1f} {'ok' if e['meets_fee_guardrail'] else 'BREACHED'}")
    print("gaming sensitivity (D):", {g: round(w["dark_days"], 3) for g, w in res["sensitivity"]["wait_for_dark"].items()})
    print("wrote reports/options/ and docs/options.md")


if __name__ == "__main__":
    main()
