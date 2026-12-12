"""
Build the summary deck (16:9 PDF) from the generated reports, so every number matches the analysis.

    python -m deck.build_deck        (or: make deck)
"""
from __future__ import annotations

import json

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import inch
from reportlab.platypus import Image, Paragraph, Table, TableStyle

from analysis.common import REPORTS, ROOT, exp02_result

OUT = ROOT / "deck" / "flexible_topups_v2.pdf"
W, H = 13.333 * inch, 7.5 * inch
M = 0.6 * inch
INK, MUTED, ACCENT, GOOD, BAD, RULE = (colors.HexColor(c) for c in
                                      ("#1b1b1b", "#5f5f5f", "#1F3A5F", "#008a17", "#c93a3a", "#d9d9d9"))
REPO = "github.com/mitra02ayan/payg-flexible-topups"

TITLE = ParagraphStyle("t", fontName="Helvetica-Bold", fontSize=26, leading=31, textColor=INK)
SUB = ParagraphStyle("s", fontName="Helvetica", fontSize=14, leading=19, textColor=MUTED)
BODY = ParagraphStyle("b", fontName="Helvetica", fontSize=13, leading=18.5, textColor=INK, alignment=TA_LEFT)
SMALL = ParagraphStyle("sm", fontName="Helvetica", fontSize=10, leading=13, textColor=MUTED)
BIG = ParagraphStyle("big", fontName="Helvetica-Bold", fontSize=40, leading=44, textColor=ACCENT)
CELL = ParagraphStyle("c", fontName="Helvetica", fontSize=11.5, leading=15, textColor=INK)
CELLB = ParagraphStyle("cb", parent=CELL, fontName="Helvetica-Bold")


def load() -> dict:
    r = {name: json.loads((REPORTS / name / f"{name}.json").read_text()) for name in ("discovery", "options", "sizing")}
    r["exp02"] = exp02_result()
    return r


# ------------------------------------------------------------------------------------------------
# Layout helpers
# ------------------------------------------------------------------------------------------------
class Deck:
    def __init__(self, path):
        from reportlab.pdfgen import canvas
        self.c = canvas.Canvas(str(path), pagesize=(W, H))
        self.c.setTitle("Flexible Top-ups v2: a PM case study")
        self.c.setAuthor("Ayan Mitra")
        self.n = 0

    def slide(self, title: str, subtitle: str | None = None):
        if self.n:
            self.c.showPage()
        self.n += 1
        c = self.c
        c.setFillColor(ACCENT)
        c.rect(0, H - 0.12 * inch, W, 0.12 * inch, stroke=0, fill=1)
        y = H - M - 0.25 * inch
        y = self.para(title, TITLE, M, y, W - 2 * M)
        if subtitle:
            y = self.para(subtitle, SUB, M, y - 4, W - 2 * M)
        c.setFont("Helvetica", 9)
        c.setFillColor(MUTED)
        c.drawString(M, 0.35 * inch, f"Flexible Top-ups v2  ·  synthetic data  ·  {REPO}")
        c.drawRightString(W - M, 0.35 * inch, str(self.n))
        return y - 0.25 * inch

    def para(self, text, style, x, y, w):
        p = Paragraph(text, style)
        _, h = p.wrap(w, H)
        p.drawOn(self.c, x, y - h)
        return y - h

    def bullets(self, items, x, y, w, style=BODY, gap=8):
        for it in items:
            y = self.para(f"•&nbsp;&nbsp;{it}", ParagraphStyle("bl", parent=style, leftIndent=14, firstLineIndent=-14), x, y, w) - gap
        return y

    def image(self, path, x, y_top, w):
        img = Image(str(path))
        ratio = img.imageHeight / img.imageWidth
        img.drawWidth, img.drawHeight = w, w * ratio
        img.drawOn(self.c, x, y_top - w * ratio)
        return y_top - w * ratio

    def table(self, rows, x, y_top, widths, header=True, highlight_row=None):
        data = [[Paragraph(str(v), CELLB if (header and i == 0) else CELL) for v in r] for i, r in enumerate(rows)]
        t = Table(data, colWidths=widths)
        style = [("LINEBELOW", (0, 0), (-1, 0), 1, ACCENT), ("LINEBELOW", (0, 1), (-1, -1), 0.4, RULE),
                 ("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("TOPPADDING", (0, 0), (-1, -1), 5),
                 ("BOTTOMPADDING", (0, 0), (-1, -1), 5)]
        if highlight_row is not None:
            style.append(("BACKGROUND", (0, highlight_row), (-1, highlight_row), colors.HexColor("#e8f3ea")))
        t.setStyle(TableStyle(style))
        _, h = t.wrap(sum(widths), H)
        t.drawOn(self.c, x, y_top - h)
        return y_top - h

    def save(self):
        self.c.save()


def fmt(x, d=2, sign=True):
    s = f"{x:+.{d}f}" if sign else f"{x:.{d}f}"
    return s.replace("-", "−")


# ------------------------------------------------------------------------------------------------
# Slides
# ------------------------------------------------------------------------------------------------
def build(path=OUT) -> int:
    r = load()
    disc, opts, siz, ex = r["discovery"], r["options"], r["sizing"], r["exp02"]["metrics"]
    seg = {s["segment"]: s for s in disc["segments"]}
    o = opts["options"]
    d = o["D"]["effect"]
    top = [seg["Dark 8-27 days"], seg["Dark all month"]]
    conc_c = sum(s["share_of_customers"] for s in top)
    conc_d = sum(s["share_of_dark_days"] for s in top)
    lit_share = disc["topup_mix"]["share_extra_topups_light_on"]
    fees = ex["fees_per_revenue"]["cuped"]
    dark = ex["dark_days_per_user"]["cuped"]
    deck = Deck(path)
    half = (W - 2 * M - 0.4 * inch) / 2

    # 1. Title
    deck.slide("Flexible Top-ups v2: the rescue top-up")
    y = deck.para("A PM case study: what to build after an A/B test says <b>iterate</b>", SUB, M, H - 2.1 * inch, W - 2 * M)
    deck.bullets([
        f"1-day top-ups cut dark days, but fees broke the guardrail ({fmt(fees['effect'] * 100)} pts vs a +0.3-pt limit)",
        f"Discovery: {lit_share:.0%} of the extra top-ups came from customers whose light was still on",
        f"Recommendation: allow 1 day <b>only when the light is off</b>. Simulated: {-d['dark_days']:.3f} fewer dark days, "
        f"fees {fmt(d['fee_pts'])} pts, revenue after fees {fmt(d['net_revenue'], 1)}",
        f"Test it on the ever-dark stratum ({siz['ever_dark_stratum']['power']:.0%} power) with a gaming guardrail",
    ], M, y - 0.4 * inch, W - 2 * M)
    deck.para("Ayan Mitra  ·  all data synthetic; every number is generated by code in the repo and checked by tests", SMALL,
              M, 1.0 * inch, W - 2 * M)

    # 2. Starting point
    y = deck.slide("Where we started: EXP-02 said ITERATE",
                   "Lowering the minimum top-up from 3 days to 1 day for everyone, 28 days, 25,778 customers")
    deck.table([["Metric", "Effect", "Verdict"],
                ["Dark days per customer (primary)", f"{fmt(dark['effect'])} days", "Better"],
                ["Top-ups per customer", f"{fmt(ex['topups_per_user']['cuped']['effect'])} ({ex['topups_per_user']['cuped']['relative_effect']:+.0%})", "More transactions"],
                ["Fees as a share of revenue (guardrail +0.3 pts)", f"{fmt(fees['effect'] * 100)} pts", "<font color='#c93a3a'><b>Breached</b></font>"],
                ["Revenue per customer", f"{fmt(ex['revenue_per_user']['cuped']['effect'], 0)}, not significant", "Flat"]],
               M, y, [5.2 * inch, 3.2 * inch, 2.6 * inch])
    deck.para("The idea works, but this version costs too much. The question for v2: <b>how do we keep customers who are short "
              "of cash lit without paying a mobile-money fee on every small top-up?</b>", BODY, M, 2.6 * inch, W - 2 * M)

    # 3. Concentration
    y = deck.slide(f"Dark days are concentrated: {conc_c:.0%} of customers have {conc_d:.0%} of them",
                   "Segments use only behaviour visible before launch: dark days in the previous 28 days")
    deck.image(REPORTS / "discovery" / "concentration.png", M, y, 7.6 * inch)
    deck.bullets([f"<b>{seg['Lit all month']['share_of_customers']:.0%}</b> of customers were lit all month: "
                  f"{seg['Lit all month']['share_of_dark_days']:.0%} of dark days",
                  "The people who need help are a minority, and identifiable in advance",
                  "No invented interviews: segments come from behaviour in the data"],
                 M + 8.0 * inch, y - 0.3 * inch, W - 2 * M - 8.0 * inch)

    # 4. Benefit vs cost
    y = deck.slide("The benefit went to the often-dark. The fees came from everyone.")
    deck.image(REPORTS / "discovery" / "benefit_vs_cost.png", M, y, 8.4 * inch)
    lit = seg["Lit all month"]
    deck.bullets([f"Lit all month: dark days {fmt(lit['dark_days']['effect'])}, but fees {fmt(lit['fees']['effect'], 1)} per customer",
                  f"Dark 8–27 days: <b>{fmt(seg['Dark 8-27 days']['dark_days']['effect'])}</b> dark days",
                  f"Dark all month: <b>{fmt(seg['Dark all month']['dark_days']['effect'])}</b> dark days"],
                 M + 8.7 * inch, y - 0.3 * inch, W - 2 * M - 8.7 * inch)

    # 5. Where fees came from
    y = deck.slide(f"{lit_share:.0%} of the extra top-ups came from customers whose light was still on",
                   "Each top-up costs a fixed fee of 20 plus 1%, so fees follow the number of top-ups")
    y = deck.image(REPORTS / "discovery" / "topup_mix.png", M + 0.8 * inch, y, W - 2 * M - 1.6 * inch)
    deck.para("<b>Insight:</b> the value is at the moment the light goes off. Lit customers buying 1–2 days add fees without "
              "adding light.", BODY, M, y - 0.15 * inch, W - 2 * M)

    # 6. Options
    y = deck.slide("Four options, sized by replaying the simulator",
                   "Each rule applied to all 25,778 customers with the same random numbers, compared with the status quo")
    rows = [["Option", "Dark days", "Fees (pts)", "Revenue after fees", "Fee limit"]]
    for k in "BCD":
        e = o[k]["effect"]
        rows.append([f"{k}. {o[k]['name']}", fmt(e["dark_days"], 3), fmt(e["fee_pts"]), fmt(e["net_revenue"], 1),
                     "<font color='#008a17'><b>inside</b></font>" if e["meets_fee_guardrail"] else "<font color='#c93a3a'>breached</font>"])
    deck.image(REPORTS / "options" / "tradeoff.png", M, y, 6.2 * inch)
    y2 = deck.table(rows, M + 6.5 * inch, y, [2.1 * inch, 0.75 * inch, 0.7 * inch, 0.9 * inch, 0.85 * inch], highlight_row=3)
    c_ = o["C"]["effect"]
    deck.para(f"<b>D keeps {d['share_of_B_benefit']:.0%} of the tested version's benefit and cuts its extra fees by "
              f"{1 - d['share_of_B_extra_fees']:.0%}.</b> A 2-day minimum (C) keeps all of the benefit but cuts the extra fees "
              f"by only {1 - c_['share_of_B_extra_fees']:.0%}, so it still breaks the guardrail.", BODY, M + 6.5 * inch,
              y2 - 0.4 * inch, W - 2 * M - 6.5 * inch)

    # 7. Risk
    wait = opts["sensitivity"]["wait_for_dark"]
    y = deck.slide("The main risk: customers gaming it",
                   "Some customers might let the light go off on purpose to buy a single cheap day")
    deck.image(REPORTS / "options" / "gaming.png", M, y, 7.2 * inch)
    deck.bullets([f"If 30% of habit-prone customers game it: benefit {-wait['0.3']['dark_days']:.3f}",
                  f"At {opts['sensitivity']['wait_share_halving_D_benefit']:.0%}: benefit halves; at about "
                  f"{opts['sensitivity']['wait_share_erasing_D_benefit']:.0%}: gone",
                  "Mitigation: measure it from week 1; fallback rule of one rescue per dark spell",
                  f"Under every habit strength tested, D stays inside the fee guardrail "
                  f"({fmt(opts['sensitivity']['habit_scale']['D']['0.5']['fee_pts'])} to {fmt(opts['sensitivity']['habit_scale']['D']['1.5']['fee_pts'])} pts)"],
                 M + 7.5 * inch, y - 0.3 * inch, W - 2 * M - 7.5 * inch)

    # 8. Solution
    y = deck.slide("The rescue top-up", "From the PRD: rules, flow and what it is not")
    deck.bullets(["<b>R1</b>  Light off: minimum top-up is 1 day",
                       "<b>R2</b>  Light on: minimum stays 3 days",
                       "<b>R5</b>  Same rule on app, USSD and mobile-money paybill",
                       "<b>R6</b>  Rescue top-ups tagged for analysis and finance",
                       "<b>R7</b>  Feature flag per market and experiment group",
                       "<b>R8</b>  One rescue per dark spell: off at launch, fallback for gaming"], M, y, half)
    deck.bullets(["<b>Flow:</b> light goes off, the SMS offers \"just 1 day\", the app and USSD show 1 day first, the kit unlocks immediately",
                  "<b>Non-goals:</b> no price change, no reminder changes, no win-back programme (separate project)",
                  "<b>Dependencies:</b> payments, app and USSD, messaging, finance, care and field ops, data"],
                 M + half + 0.4 * inch, y, half)

    # 9. Experiment plan
    s, w = siz["ever_dark_stratum"], siz["whole_market"]
    f = siz["fee_guardrail"]
    y = deck.slide("Experiment plan: aim the measurement where the effect is",
                   "Randomise everyone; pre-register the ever-dark stratum (1+ dark day before launch) as the primary metric")
    y = deck.table([["Analysis", "Customers", "Expected effect", "Detectable", "Power"],
                    ["Ever-dark stratum (primary)", f"{s['customers']:,}", fmt(s["expected_effect"], 3), f"{s['mde']:.3f}", f"<b>{s['power']:.0%}</b>"],
                    ["Whole market", f"{w['customers']:,}", fmt(w["expected_effect"], 3), f"{w['mde']:.3f}", f"{w['power']:.0%}"]],
                   M, y, [3.4 * inch, 1.5 * inch, 1.8 * inch, 1.5 * inch, 1.2 * inch], highlight_row=1)
    deck.bullets([f"The stratum is {s['share_of_customers']:.0%} of customers and {s['share_of_dark_days']:.0%} of dark days; "
                  "defined only from pre-launch data, so it cannot be cherry-picked",
                  f"Fee guardrail measured to ±{f['ci_half_width_pts']:.3f} pts; if the interval crosses +0.3 pts the rule is HOLD and extend, not ship",
                  "Gaming guardrail: top-ups made while the light is on should not fall",
                  "Weekly O'Brien–Fleming looks keep early stopping honest"],
                 M, y - 0.35 * inch, W - 2 * M)

    # 10. Launch
    y = deck.slide("Launch plan and kill criteria")
    deck.table([["Phase", "Who", "Length"],
                ["Readiness", "Nobody", "1–2 weeks"], ["Canary", "2%, one region", "3 days"],
                ["Experiment", "50%", "28 days"], ["Rollout", "95%", "2 weeks"], ["Holdout read", "5%", "8 weeks"]],
               M, y, [2.0 * inch, 2.0 * inch, 1.6 * inch])
    deck.bullets(["<b>Kill:</b> any paid-but-not-unlocked case; sample ratio mismatch; fee interval fully above +0.3 pts",
                  "<b>Gaming:</b> lit top-ups significantly below control: switch on R8 and re-measure",
                  "<b>Rollback:</b> feature flag, minutes, no release; customers keep days already bought",
                  "<b>Lesson carried over:</b> test assignment logging on every app version (EXP-03 lost its old-app logs)"],
                 M + 6.2 * inch, y, W - 2 * M - 6.2 * inch)

    # 11. Method
    y = deck.slide("How this was built", "Everything reproducible from one command; nothing taken on trust")
    deck.bullets(["Data: the companion experimentation platform's simulator and dbt warehouse, pinned to an exact commit",
                  "Discovery, option sizing and power: Python on DuckDB; options replayed with common random numbers",
                  "Assumptions stated and stress-tested (habit strength, gaming)",
                  "Every number in the PRD, plans and this deck is generated or checked by tests; CI rebuilds it all",
                  f"Code and documents: <b>{REPO}</b>"], M, y, W - 2 * M)
    deck.save()
    return deck.n


def main():
    n = build()
    print(f"wrote {OUT.relative_to(ROOT)} ({n} slides)")


if __name__ == "__main__":
    main()
