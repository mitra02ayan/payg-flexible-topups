"""The deck builds from the reports and quotes their numbers."""
import json

import pytest
from pypdf import PdfReader

from analysis.common import REPORTS
from deck import build_deck


@pytest.fixture(scope="module")
def text(wh, tmp_path_factory):
    path = tmp_path_factory.mktemp("deck") / "deck.pdf"
    n = build_deck.build(path)
    reader = PdfReader(str(path))
    assert len(reader.pages) == n == 11
    return " ".join(" ".join(p.extract_text().split()) for p in reader.pages).replace("−", "-")


def test_deck_quotes_the_reports(text):
    opts = json.loads((REPORTS / "options" / "options.json").read_text())
    siz = json.loads((REPORTS / "sizing" / "sizing.json").read_text())
    disc = json.loads((REPORTS / "discovery" / "discovery.json").read_text())
    d = opts["options"]["D"]["effect"]
    assert f"{-d['dark_days']:.3f} fewer dark days" in text
    assert f"{disc['topup_mix']['share_extra_topups_light_on']:.0%} of the extra top-ups" in text
    assert f"D keeps {d['share_of_B_benefit']:.0%} of the tested version's benefit" in text
    assert f"{siz['ever_dark_stratum']['power']:.0%} power" in text
    assert f"{siz['ever_dark_stratum']['customers']:,}" in text
