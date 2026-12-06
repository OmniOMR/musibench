"""OMR-NED gives the numbers `musicdiff` gives (docs/metrics/omr-ned.md).

The pairs and the values `musicdiff` 6.0 computes on them are in
`tests/reference/omr-ned/`, with the scripts that made them. Each pair goes
through the evaluation's own task function, so the handling of an unreadable
prediction and of an unusable gold is checked too, not only the metric.
"""

import json
from pathlib import Path
from typing import Any

import pytest

from musibench.evaluation.run import evaluate_task
from musibench.metrics.omr_ned import OmrNed

REFERENCE = Path(__file__).parent / "reference" / "omr-ned"
EXPECTED: dict[str, Any] = json.loads((REFERENCE / "expected.json").read_text())

UNREADABLE_PREDICTIONS = {"not-xml"}


def evaluate(pair: str) -> Any:
    [gold] = (REFERENCE / "gold" / pair).iterdir()
    [predicted] = (REFERENCE / "predicted" / pair).iterdir()
    return evaluate_task(("musibench.metrics.omr_ned", "OmrNed", pair, gold, predicted))


def test_the_reference_was_computed_with_the_pinned_musicdiff() -> None:
    from importlib.metadata import version

    assert EXPECTED["musicdiff"] == version("musicdiff")


@pytest.mark.parametrize("pair", sorted(EXPECTED["pairs"]))
def test_a_pair(pair: str) -> None:
    expected = EXPECTED["pairs"][pair]
    outcome = evaluate(pair)

    if expected is None:
        # musicdiff skips a pair whose gold has no parts, here because it cannot be parsed
        assert (outcome.status, outcome.reason) == ("skipped", "gold not usable")
        return

    assert outcome.state == {
        "edit_distance": expected["edit_distance"],
        "gold_size": expected["gold_size"],
        "predicted_size": expected["predicted_size"],
    }
    assert OmrNed().finalize(outcome.state)["NED"] == expected["omr_ned"]
    if pair in UNREADABLE_PREDICTIONS:
        # musicdiff compares it as an empty score; Musibench does too, and says so
        assert (outcome.status, outcome.reason) == ("failed", "cannot parse")
    else:
        assert outcome.status == "ok"


def test_the_split_value_is_that_of_diff_ml_training() -> None:
    metric = OmrNed()
    outcomes = [evaluate(pair) for pair in EXPECTED["diff_ml_training"]["pairs"]]
    state = metric.merge([outcome.state for outcome in outcomes if outcome.status != "skipped"])

    assert metric.finalize(state)["NED"] == EXPECTED["diff_ml_training"]["omr_ned"]
