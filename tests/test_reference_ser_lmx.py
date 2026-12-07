"""SER for LMX gives the numbers Zeus and OLiMPiC give (docs/metrics/ser.md#ser-lmx).

The pairs, the gold LMX that Zeus's `convert_musicxml` makes of them and the
values its `symbol_error_rate` computes (equal to OLiMPiC's `ser_metric`) are
in `tests/reference/ser-lmx/`, with the scripts that made them. Each pair goes
through the evaluation's own task function.
"""

import json
from pathlib import Path
from typing import Any

import pytest

from musibench.evaluation.run import evaluate_task
from musibench.metrics.ser import SerLmx

REFERENCE = Path(__file__).parent / "reference" / "ser-lmx"
EXPECTED: dict[str, Any] = json.loads((REFERENCE / "expected.json").read_text())


def evaluate(pair: str) -> Any:
    gold = REFERENCE / "gold" / pair / "transcription.musicxml"
    predicted = REFERENCE / "predicted" / pair / "transcription.lmx"
    return evaluate_task(("musibench.metrics.ser", "SerLmx", pair, gold, predicted))


def percent(state: dict[str, int]) -> float:
    """As Zeus and OLiMPiC compute it, so that the comparison can be exact."""
    return 100 * state["edits"] / state["gold_tokens"]


def test_the_reference_was_computed_with_the_pinned_lmx() -> None:
    from importlib.metadata import version

    assert EXPECTED["linearized-musicxml"] == version("linearized-musicxml")


@pytest.mark.parametrize("pair", sorted(EXPECTED["pairs"]))
def test_a_pair(pair: str) -> None:
    expected = EXPECTED["pairs"][pair]
    outcome = evaluate(pair)

    if "gold_lmx" not in expected:
        # Zeus leaves a sample it cannot convert out of its dataset
        assert (outcome.status, outcome.reason) == ("skipped", "gold not usable")
        return

    gold_tokens = expected["gold_lmx"].split()
    assert SerLmx().gold_tokens(REFERENCE / "gold" / pair / "transcription.musicxml") == (
        gold_tokens
    )
    if "predicted" in expected:
        # not handled by the reference; Musibench deletes every gold token
        assert (outcome.status, outcome.reason) == ("failed", "cannot parse")
        assert outcome.state["edits"] == outcome.state["gold_tokens"] == len(gold_tokens)
        return

    assert outcome.status == "ok"
    assert percent(outcome.state) == expected["SER"]
    assert percent(outcome.state["no_tuplets"]) == expected["SER-nt"]


def test_the_split_value_is_that_of_the_whole_dataset() -> None:
    metric = SerLmx()
    pairs = [
        pair
        for pair, expected in EXPECTED["pairs"].items()
        if "gold_lmx" in expected and "predicted" not in expected
    ]
    state = metric.merge([evaluate(pair).state for pair in pairs])

    assert len(pairs) == EXPECTED["split"]["pairs"]
    assert percent(state) == EXPECTED["split"]["SER"]
    assert percent(state["no_tuplets"]) == EXPECTED["split"]["SER-nt"]
