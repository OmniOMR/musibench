"""SER for kern gives the numbers SMT gives (docs/metrics/ser.md#ser-kern).

The pairs, the text SMT scores of each file and the values its
`compute_poliphony_metrics` computes are in `tests/reference/ser-kern/`, with
the scripts that made them. Each pair goes through the evaluation's own task
function.
"""

import json
from pathlib import Path
from typing import Any

import pytest

from musibench.evaluation.run import evaluate_task
from musibench.metrics.ser import SerKern, kern_tokens
from musibench.metrics.vendor.smt.kern import parse_krn_content

REFERENCE = Path(__file__).parent / "reference" / "ser-kern"
EXPECTED: dict[str, Any] = json.loads((REFERENCE / "expected.json").read_text())


def evaluate(pair: str) -> Any:
    gold = REFERENCE / "gold" / pair / "transcription.krn"
    predicted = REFERENCE / "predicted" / pair / "transcription.krn"
    return evaluate_task(("musibench.metrics.ser", "SerKern", pair, gold, predicted))


def percent(state: dict[str, int]) -> float:
    """As SMT's `compute_metric` computes it, so that the comparison can be exact."""
    return 100.0 * state["edits"] / state["gold_tokens"]


@pytest.mark.parametrize("pair", sorted(EXPECTED["pairs"]))
def test_a_pair(pair: str) -> None:
    expected = EXPECTED["pairs"][pair]
    outcome = evaluate(pair)

    gold = (REFERENCE / "gold" / pair / "transcription.krn").read_text(encoding="utf-8")
    assert kern_tokens(gold) == parse_krn_content(expected["gold_scored"])
    if "predicted" in expected:
        # not handled by SMT; Musibench deletes every gold token
        assert (outcome.status, outcome.reason) == ("failed", "cannot parse")
        assert outcome.state["edits"] == outcome.state["gold_tokens"]
        return

    predicted = (REFERENCE / "predicted" / pair / "transcription.krn").read_text("utf-8")
    assert kern_tokens(predicted) == parse_krn_content(expected["predicted_scored"])
    assert outcome.status == "ok"
    assert percent(outcome.state) == expected["SER"]


def test_the_split_value_is_that_of_the_whole_dataset() -> None:
    pairs = [pair for pair, expected in EXPECTED["pairs"].items() if "predicted" not in expected]
    state = SerKern().merge([evaluate(pair).state for pair in pairs])

    assert len(pairs) == EXPECTED["split"]["pairs"]
    assert percent(state) == EXPECTED["split"]["SER"]
