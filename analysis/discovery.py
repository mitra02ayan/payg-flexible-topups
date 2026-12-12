"""
Discovery: who goes dark, who 1-day top-ups (EXP-02) actually helped, and where the extra fees came from.

Segments use only behaviour the company can see before a change ships: each customer's dark days in the 28 days
before EXP-02 started. The simulator's hidden risk profiles are never read.

Writes reports/discovery/discovery.json, three charts, and docs/discovery.md (generated, so its numbers always
match the data).
"""
from __future__ import annotations

import json

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from analysis.common import FEE_FIXED, REPORTS, ROOT, connect, raw  # noqa: E402

OUT = REPORTS / "discovery"
EXP02_START, EXP02_END = "2025-04-07", "2025-05-04"
SEGMENTS = ["Lit all month", "Dark 1-7 days", "Dark 8-27 days", "Dark all month"]
BLUE, GREY, GOOD, BAD = "#257de0", "#9c9c9c", "#008a17", "#ec4647"


# ------------------------------------------------------------------------------------------------
# Data
# ------------------------------------------------------------------------------------------------
def customers(con) -> pd.DataFrame:
    """One row per EXP-02 customer: arm, segment from pre-period dark days, and window outcomes."""
    df = con.sql("""
        select user_id, variant, dark_days::int as dark_days, topups, revenue, fees, pre_dark_days::int as pre_dark_days
        from marts.exp_user_metrics where experiment_id = 'EXP-02'
    """).df()
    df["segment"] = pd.cut(df["pre_dark_days"], bins=[-1, 0, 7, 27, 28], labels=SEGMENTS).astype(str)
    return df


def topups(con) -> pd.DataFrame:
    """EXP-02 window top-ups, tagged by whether the light was already off and whether it was a small (<3 day) top-up."""
    return con.sql(f"""
        select t.user_id, m.variant, t.days_bought, t.amount, t.fee,
               cast(t.topup_ts as date) > t.credit_end_before as was_dark,
               t.days_bought < 3 as is_small
        from '{raw("topups")}' t
        join marts.exp_user_metrics m on m.user_id = t.user_id and m.experiment_id = 'EXP-02'
        where cast(t.topup_ts as date) between date '{EXP02_START}' and date '{EXP02_END}'
    """).df()


# ------------------------------------------------------------------------------------------------
# Analysis
# ------------------------------------------------------------------------------------------------
def diff(t: pd.Series, c: pd.Series) -> dict:
    """Treatment minus control with a 95% CI (Welch)."""
    effect = float(t.mean() - c.mean())
    se = float(np.sqrt(t.var(ddof=1) / len(t) + c.var(ddof=1) / len(c)))
    return {"control": float(c.mean()), "effect": effect, "ci_low": effect - 1.96 * se, "ci_high": effect + 1.96 * se}


def segment_table(df: pd.DataFrame) -> list[dict]:
    ctrl_dark = df.loc[df.variant == "control", "dark_days"].sum()
    rows = []
    for seg in SEGMENTS:
        g = df[df.segment == seg]
        c, t = g[g.variant == "control"], g[g.variant == "treatment"]
        row = {"segment": seg, "customers": len(g), "share_of_customers": len(g) / len(df),
               "share_of_dark_days": float(c.dark_days.sum() / ctrl_dark)}
        for col in ["dark_days", "topups", "fees", "revenue"]:
            row[col] = diff(t[col], c[col])
        # extra fees this segment adds if everyone got the change: per-customer effect x customers
        row["extra_fees_total"] = row["fees"]["effect"] * len(g)
        rows.append(row)
    total_extra = sum(r["extra_fees_total"] for r in rows)
    total_dark_saved = sum(-r["dark_days"]["effect"] * r["customers"] for r in rows)
    for r in rows:
        r["share_of_extra_fees"] = r["extra_fees_total"] / total_extra
        r["share_of_dark_days_saved"] = -r["dark_days"]["effect"] * r["customers"] / total_dark_saved
    return rows


def topup_mix(tp: pd.DataFrame, df: pd.DataFrame) -> dict:
    """Top-ups per customer by (light off / on) x (small / normal), per arm, and where the net extra top-ups came from."""
    n = df.groupby("variant").size()
    mix = {}
    for arm in ["control", "treatment"]:
        a = tp[tp.variant == arm]
        mix[arm] = {f"{'dark' if d else 'lit'}_{'small' if s else 'normal'}": float(len(a[(a.was_dark == d) & (a.is_small == s)]) / n[arm])
                    for d in (True, False) for s in (True, False)}
        mix[arm]["fees_per_customer"] = float(a.fee.sum() / n[arm])
    net_dark = sum(mix["treatment"][k] - mix["control"][k] for k in ("dark_small", "dark_normal"))
    net_lit = sum(mix["treatment"][k] - mix["control"][k] for k in ("lit_small", "lit_normal"))
    return {**mix, "net_extra_topups_light_off": net_dark, "net_extra_topups_light_on": net_lit,
            "share_extra_topups_light_on": net_lit / (net_dark + net_lit),
            "fixed_fee_per_topup": FEE_FIXED}


# ------------------------------------------------------------------------------------------------
# Charts
# ------------------------------------------------------------------------------------------------
def _style(ax):
    ax.spines[["top", "right"]].set_visible(False)
    ax.tick_params(length=0)
    ax.grid(axis="x", color="#e6e6e6", linewidth=0.8)
    ax.set_axisbelow(True)


def chart_concentration(rows, path):
    fig, ax = plt.subplots(figsize=(7.5, 3.2))
    y = np.arange(len(rows))[::-1]
    h = 0.36
    ax.barh(y + h / 2, [r["share_of_customers"] for r in rows], h, color=GREY, label="Share of customers")
    ax.barh(y - h / 2, [r["share_of_dark_days"] for r in rows], h, color=BLUE, label="Share of dark days")
    for yi, r in zip(y, rows, strict=True):
        ax.text(r["share_of_customers"] + 0.01, yi + h / 2, f"{r['share_of_customers']:.0%}", va="center", fontsize=8.5)
        ax.text(r["share_of_dark_days"] + 0.01, yi - h / 2, f"{r['share_of_dark_days']:.0%}", va="center", fontsize=8.5)
    ax.set_yticks(y, [r["segment"] for r in rows])
    ax.xaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(1.0, decimals=0))
    ax.set_xlim(0, 0.75)
    top = rows[2:]
    ax.set_title(f"Dark days are concentrated: {sum(r['share_of_customers'] for r in top):.0%} of customers have "
                 f"{sum(r['share_of_dark_days'] for r in top):.0%} of them", loc="left", fontsize=10.5)
    ax.legend(frameon=False, fontsize=8.5, loc="lower right")
    _style(ax)
    fig.text(0.01, 0.01, "Segment = dark days in the 28 days before EXP-02. Dark days counted in the EXP-02 control group.",
             fontsize=7.5, color="#666")
    fig.tight_layout(rect=(0, 0.04, 1, 1))
    fig.savefig(path, dpi=160)
    plt.close(fig)


def chart_benefit_vs_cost(rows, path):
    fig, axes = plt.subplots(1, 2, figsize=(8.5, 3.2), sharey=True)
    y = np.arange(len(rows))[::-1]
    for ax, key, title, fmt in [(axes[0], "dark_days", "Dark days per customer (28 days)", "{:+.2f}"),
                                (axes[1], "fees", "Mobile-money fees per customer", "{:+.1f}")]:
        for yi, r in zip(y, rows, strict=True):
            e = r[key]
            significant = e["ci_low"] > 0 or e["ci_high"] < 0
            good = (e["effect"] < 0) if key == "dark_days" else False
            color = (GOOD if good else BAD) if significant else GREY
            ax.plot([e["ci_low"], e["ci_high"]], [yi, yi], color=color, linewidth=2)
            ax.plot(e["effect"], yi, "o", color=color, markersize=7)
            ax.text(e["effect"], yi - 0.32, fmt.format(e["effect"]), fontsize=8.5, ha="center")
        ax.axvline(0, color="#555", linewidth=0.8)
        ax.set_ylim(-0.6, len(rows) - 0.5)
        ax.set_title(title, loc="left", fontsize=10)
        _style(ax)
    axes[0].set_yticks(y, [r["segment"] for r in rows])
    fig.suptitle("1-day top-ups (EXP-02) helped the often-dark, but charged fees on everyone", x=0.01, ha="left", fontsize=10.5)
    fig.text(0.01, 0.01, "Treatment minus control, 95% CI. Green = better, red = worse, grey = not significant.",
             fontsize=7.5, color="#666")
    fig.tight_layout(rect=(0, 0.04, 1, 0.95))
    fig.savefig(path, dpi=160)
    plt.close(fig)


def chart_topup_mix(mix, path):
    keys = [("lit_normal", "Light on, 3+ days"), ("lit_small", "Light on, 1-2 days"),
            ("dark_normal", "Light off, 3+ days"), ("dark_small", "Light off, 1-2 days")]
    colors = ["#c8c8c8", BAD, "#8fb8ea", GOOD]
    fig, ax = plt.subplots(figsize=(7.5, 2.7))
    for yi, arm in [(1, "control"), (0, "treatment")]:
        left = 0.0
        for (k, label), col in zip(keys, colors, strict=True):
            v = mix[arm][k]
            if v > 0:
                ax.barh(yi, v, left=left, color=col, edgecolor="white", linewidth=2, label=label if yi == 0 else None)
                if v > 0.25:
                    ax.text(left + v / 2, yi, f"{v:.2f}", ha="center", va="center", fontsize=8.5)
                left += v
        ax.text(left + 0.04, yi, f"{left:.2f} top-ups", va="center", fontsize=8.5)
    ax.set_yticks([1, 0], ["Control (3-day minimum)", "Treatment (1-day minimum)"])
    ax.set_xlim(0, 4.3)
    fig.suptitle(f"{mix['share_extra_topups_light_on']:.0%} of the extra top-ups came from customers whose light was still on",
                 x=0.01, ha="left", fontsize=10.5)
    ax.legend(frameon=False, fontsize=8, ncol=2, loc="upper center", bbox_to_anchor=(0.45, -0.02))
    ax.spines[["top", "right", "left", "bottom"]].set_visible(False)
    ax.tick_params(length=0)
    ax.set_xticks([])
    fig.tight_layout()
    fig.savefig(path, dpi=160)
    plt.close(fig)


# ------------------------------------------------------------------------------------------------
# Write-up
# ------------------------------------------------------------------------------------------------
def write_markdown(rows, mix, path):
    by = {r["segment"]: r for r in rows}
    lit, often, always = by["Lit all month"], by["Dark 8-27 days"], by["Dark all month"]
    concentrated = often["share_of_customers"] + always["share_of_customers"]
    concentrated_dark = often["share_of_dark_days"] + always["share_of_dark_days"]
    md = f"""# Discovery: who 1-day top-ups helped, and who they cost

*Generated by `analysis/discovery.py` from the simulated data. Do not edit by hand.*

Segments use only what the company could see before shipping: each customer's dark days in the 28 days before EXP-02.

## 1. Dark days are concentrated

![Concentration](../reports/discovery/concentration.png)

- **{concentrated:.0%} of customers** (dark 8+ of the last 28 days) account for **{concentrated_dark:.0%} of dark days**.
- **{lit['share_of_customers']:.0%} of customers** were lit all month and account for only {lit['share_of_dark_days']:.0%} of dark days.

## 2. The benefit went to the often-dark; the fees came from everyone

![Benefit vs cost](../reports/discovery/benefit_vs_cost.png)

| Segment | Customers | Dark days (control) | Effect on dark days | Effect on fees | Share of dark days saved | Share of extra fees |
|---|---|---|---|---|---|---|
""" + "\n".join(
        f"| {r['segment']} | {r['customers']:,} | {r['dark_days']['control']:.1f} | "
        f"{r['dark_days']['effect']:+.2f} [{r['dark_days']['ci_low']:+.2f}, {r['dark_days']['ci_high']:+.2f}] | "
        f"{r['fees']['effect']:+.1f} [{r['fees']['ci_low']:+.1f}, {r['fees']['ci_high']:+.1f}] | "
        f"{r['share_of_dark_days_saved']:.0%} | {r['share_of_extra_fees']:.0%} |" for r in rows) + f"""

- **Lit all month:** dark days did not change ({lit['dark_days']['effect']:+.2f}), but these customers made {lit['topups']['effect']:.2f} more top-ups each and paid {lit['fees']['effect']:.1f} more in fees. They are **{lit['share_of_extra_fees']:.0%} of the extra fees** for **{max(lit['share_of_dark_days_saved'], 0):.0%} of the benefit**.
- **Dark 8-27 days:** dark days fell by {-often['dark_days']['effect']:.2f} per customer, the clearest benefit.
- **Dark all month:** dark days fell by {-always['dark_days']['effect']:.2f}, and revenue rose by {always['revenue']['effect']:.0f} per customer [{always['revenue']['ci_low']:+.0f}, {always['revenue']['ci_high']:+.0f}], suggesting some customers who had stopped paying started again.

## 3. Where the extra fees came from

![Top-up mix](../reports/discovery/topup_mix.png)

Every top-up costs the company a fixed fee of {mix['fixed_fee_per_topup']:.0f} plus 1%, so fees track the **number** of top-ups.

- 1-day top-ups added **{mix['net_extra_topups_light_on'] + mix['net_extra_topups_light_off']:.2f} top-ups per customer** over 28 days.
- **{mix['net_extra_topups_light_on']:.2f}** of them came from customers whose **light was still on**: they split payments they would have made anyway into smaller ones.
- **{mix['net_extra_topups_light_off']:.2f}** came from customers whose **light was off**: the rescue the feature was built for.

## 4. What this means for v2

1. The value is in the **moment the light goes off**. Lit customers buying 1-2 days add fees without adding light.
2. An option that allows small top-ups **only when the light is off** (option D, "rescue top-up") should keep most of the dark-day benefit and remove a large share of the extra fees. Step 4 sizes this against a 2-day minimum.
3. Customers who were dark all month responded with more revenue, not just more transactions: worth a dedicated win-back flow later.
"""
    path.write_text(md)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    con = connect()
    df, tp = customers(con), topups(con)
    rows, mix = segment_table(df), topup_mix(tp, df)
    (OUT / "discovery.json").write_text(json.dumps({"segments": rows, "topup_mix": mix}, indent=2))
    chart_concentration(rows, OUT / "concentration.png")
    chart_benefit_vs_cost(rows, OUT / "benefit_vs_cost.png")
    chart_topup_mix(mix, OUT / "topup_mix.png")
    write_markdown(rows, mix, ROOT / "docs" / "discovery.md")

    print(f"{'segment':16} {'customers':>9} {'dark share':>10} {'dark days':>10} {'fees':>8} {'extra fees':>10}")
    for r in rows:
        print(f"{r['segment']:16} {r['customers']:>9,} {r['share_of_dark_days']:>10.0%} {r['dark_days']['effect']:>+10.2f} "
              f"{r['fees']['effect']:>+8.1f} {r['share_of_extra_fees']:>10.0%}")
    print(f"extra top-ups per customer: light on {mix['net_extra_topups_light_on']:+.2f}, "
          f"light off {mix['net_extra_topups_light_off']:+.2f} ({mix['share_extra_topups_light_on']:.0%} light on)")
    print("wrote reports/discovery/ and docs/discovery.md")


if __name__ == "__main__":
    main()
