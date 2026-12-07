"""TEDn gives the costs OLiMPiC gives (docs/metrics/tedn.md).

The pairs and the costs OLiMPiC's `TEDn_lmx_xml` computes on them are in
`tests/reference/tedn/`, with the scripts that made them. OLiMPiC is given
each prediction as LMX, Musibench as the MusicXML the `lmx` Decoder makes of
it, which is how the metric page claims the two agree. Each pair goes through
the evaluation's own task function.
"""

import json
from pathlib import Path
from typing import Any

import pytest

from musibench.evaluation.run import evaluate_task
from musibench.metrics.tedn import Tedn

REFERENCE = Path(__file__).parent / "reference" / "tedn"
EXPECTED: dict[str, Any] = json.loads((REFERENCE / "expected.json").read_text())

UNREADABLE_PREDICTIONS = {"not-xml", "two-predicted-parts"}


def evaluate(pair: str) -> Any:
    gold = REFERENCE / "gold" / pair / "transcription.musicxml"
    predicted = REFERENCE / "predicted" / pair / "transcription.musicxml"
    return evaluate_task(("musibench.metrics.tedn", "Tedn", pair, gold, predicted))


def test_the_reference_was_computed_with_the_pinned_zss() -> None:
    from importlib.metadata import version

    assert EXPECTED["zss"] == version("zss")


@pytest.mark.parametrize("pair", sorted(EXPECTED["pairs"]))
def test_a_pair(pair: str) -> None:
    expected = EXPECTED["pairs"][pair]
    outcome = evaluate(pair)

    if "gold" in expected:
        assert (outcome.status, outcome.reason) == ("skipped", "gold not usable")
        return

    assert outcome.state == {"edit_cost": expected["edit_cost"], "gold_cost": expected["gold_cost"]}
    if pair in UNREADABLE_PREDICTIONS:
        # compared as an empty part, as OLiMPiC does when it cannot delinearize
        assert (outcome.status, outcome.reason) == ("failed", "cannot parse")
    else:
        assert outcome.status == "ok"


def test_the_split_value_is_that_of_the_whole_dataset() -> None:
    metric = Tedn()
    pairs = [pair for pair, expected in EXPECTED["pairs"].items() if "gold" not in expected]
    state = metric.merge([evaluate(pair).state for pair in pairs])

    assert len(pairs) == EXPECTED["split"]["pairs"]
    assert state == {
        "edit_cost": EXPECTED["split"]["edit_cost"],
        "gold_cost": EXPECTED["split"]["gold_cost"],
    }
    assert 100 * state["edit_cost"] / state["gold_cost"] == EXPECTED["split"]["TEDn"]


def test_a_gold_above_the_size_limit_is_skipped(monkeypatch: pytest.MonkeyPatch) -> None:
    from musibench.metrics import tedn
    from musibench.metrics.base import GoldUnusable

    gold = REFERENCE / "gold" / "identical" / "transcription.musicxml"
    predicted = REFERENCE / "predicted" / "identical" / "transcription.musicxml"
    monkeypatch.setattr(tedn, "MAX_GOLD_ELEMENTS", 50)

    with pytest.raises(GoldUnusable, match=r"the gold part has \d+ elements, .* at most 50"):
        Tedn().evaluate_sample(gold, predicted)
