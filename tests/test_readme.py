"""The README's headline numbers match the reports."""
import json

from analysis.common import REPORTS, ROOT, exp02_result

README = (ROOT / "README.md").read_text()


def test_readme_numbers(wh):
    disc = json.loads((REPORTS / "discovery" / "discovery.json").read_text())
    opts = json.loads((REPORTS / "options" / "options.json").read_text())
    siz = json.loads((REPORTS / "sizing" / "sizing.json").read_text())
    seg = {s["segment"]: s for s in disc["segments"]}
    top = [seg["Dark 8-27 days"], seg["Dark all month"]]
    checks = [
        f"+{exp02_result()['metrics']['fees_per_revenue']['cuped']['effect'] * 100:.2f} pts",
        f"{sum(s['share_of_customers'] for s in top):.0%} of customers have {sum(s['share_of_dark_days'] for s in top):.0%} of the dark days",
        f"{disc['topup_mix']['share_extra_topups_light_on']:.0%} of the extra top-ups",
        f"**{opts['options']['D']['effect']['share_of_B_benefit']:.0%}**",
        f"**{1 - opts['options']['D']['effect']['share_of_B_extra_fees']:.0%}**",
        f"**{siz['whole_market']['power']:.0%}** power",
        f"**{siz['ever_dark_stratum']['power']:.0%}** power",
        f"{siz['ever_dark_stratum']['share_of_customers']:.0%} of customers and {siz['ever_dark_stratum']['share_of_dark_days']:.0%} of dark days",
    ]
    for k in "BCD":
        e = opts["options"][k]["effect"]
        checks.append(f"{e['dark_days']:+.3f}".replace("-", "−"))
        checks.append(f"{e['net_revenue']:+.1f}".replace("-", "−"))
    for c in checks:
        assert c in README, f"README should contain {c!r}"
