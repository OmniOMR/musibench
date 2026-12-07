"""The CollabScore edit rates count what CollabScore counts (docs/metrics/collabscore.md).

The pairs and the counts that CollabScore's `diff_classes.py` makes of them
are in `tests/reference/collabscore-edit-rate/`, with the scripts that made
them. Each pair goes through the evaluation's own task function.
"""

import json
from pathlib import Path
from typing import Any

import pytest

from musibench.evaluation.run import evaluate_task
from musibench.metrics.collabscore import CATEGORIES, NOT_COUNTED, CollabScoreEditRate

REFERENCE = Path(__file__).parent / "reference" / "collabscore-edit-rate"
EXPECTED: dict[str, Any] = json.loads((REFERENCE / "expected.json").read_text())
VALUE_NAMES = {"notes": "CS-notes", "context": "CS-context", "lyrics": "CS-lyrics"}


def evaluate(pair: str) -> Any:
    [gold] = (REFERENCE / "gold" / pair).iterdir()
    [predicted] = (REFERENCE / "predicted" / pair).iterdir()
    return evaluate_task(
        ("musibench.metrics.collabscore", "CollabScoreEditRate", pair, gold, predicted)
    )


def test_the_reference_was_computed_with_the_pinned_musicdiff() -> None:
    from importlib.metadata import version

    assert EXPECTED["musicdiff"] == version("musicdiff")


@pytest.mark.parametrize("pair", sorted(EXPECTED["pairs"]))
def test_a_pair(pair: str) -> None:
    expected = EXPECTED["pairs"][pair]
    outcome = evaluate(pair)

    if "predicted" in expected:
        # CollabScore skips the pair; Musibench counts every gold object as deleted
        assert (outcome.status, outcome.reason) == ("failed", "cannot parse")
        gold = expected["gold"]
        assert outcome.state == {
            category: {"operations": gold[category], "gold": gold[category]}
            for category in CATEGORIES
        }
        return

    assert outcome.status == "ok"
    assert outcome.state == {
        category: {
            "operations": expected[category]["operations"],
            "gold": expected[category]["gold"],
        }
        for category in CATEGORIES
    }
    operations = outcome.diagnostics["operations"]
    for category in CATEGORIES:
        assert operations[category] == expected[category]["by_name"]
    counted = sum(expected[category]["operations"] for category in CATEGORIES)
    assert sum(operations[NOT_COUNTED].values()) == expected["all_operations"] - counted

    # the rates as MdiffScoreReport.metric prints them
    values = CollabScoreEditRate().finalize(outcome.state)
    for category, name in VALUE_NAMES.items():
        rate = expected[category]["rate"]
        value = values[name]
        if rate in ("N/A", "division by zero"):
            assert value is None
        else:
            assert value is not None and f"{value * 100:.2f}" == rate


def test_a_missing_prediction_deletes_every_gold_object() -> None:
    [gold] = (REFERENCE / "gold" / "lyrics").iterdir()

    state, diagnostics = CollabScoreEditRate().evaluate_sample(gold, None)

    expected = EXPECTED["pairs"]["lyrics"]
    assert state == {
        category: {"operations": expected[category]["gold"], "gold": expected[category]["gold"]}
        for category in CATEGORIES
    }
    assert CollabScoreEditRate().finalize(state) == {
        "CS-notes": 1.0,
        "CS-context": 1.0,
        "CS-lyrics": 1.0,
    }
    assert diagnostics is None
