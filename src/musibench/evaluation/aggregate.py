"""Merging the per-sample results per page, per score and for the split: `aggregates.json`.

Values of a group are micro-averaged: `finalize(merge(states))` over its `ok`
and `failed` samples. Distribution statistics are over the per-sample values
that are not `None`. See docs/prediction-folder-structure.md#aggregatesjson.
"""

import math
from collections.abc import Mapping
from typing import Any

from ..metrics.base import MetricDeclaration
from ..samples import Score
from .store import SampleResult

PERCENTILES = {"min": 0, "p10": 10, "median": 50, "p90": 90, "max": 100}


def aggregate(
    metric: MetricDeclaration, results: list[SampleResult], scores: Mapping[str, Score]
) -> dict[str, Any]:
    """`aggregates.json` of one binding, from its results in sample order.

    `scores` gives the score of each page; a page it lacks has an unknown score.
    """
    pages: dict[str, list[SampleResult]] = {}
    for result in results:
        pages.setdefault(result.sample.page, []).append(result)
    by_score: dict[Score, list[str]] = {}
    for page in pages:
        by_score.setdefault(scores.get(page, Score()), []).append(page)
    return {
        "split": group(metric, results),
        "pages": [{"page": page, **group(metric, members)} for page, members in pages.items()],
        "scores": [
            {
                **score.to_json(),
                "pages": members,
                **group(metric, [result for page in members for result in pages[page]]),
            }
            for score, members in by_score.items()
        ],
    }


def group(metric: MetricDeclaration, results: list[SampleResult]) -> dict[str, Any]:
    """The counts, merged state, values and distribution of one group of samples."""
    names = [value.name for value in metric.VALUES]
    evaluated = [result for result in results if result.status != "skipped"]

    state = metric.merge([result.state for result in evaluated if result.state is not None])
    values: dict[str, float | None] = metric.finalize(state) if evaluated else dict.fromkeys(names)

    return {
        "samples": len(results),
        "ok": sum(1 for result in results if result.status == "ok"),
        "failed": sum(1 for result in results if result.status == "failed"),
        "skipped": sum(1 for result in results if result.status == "skipped"),
        "no_value": {
            name: sum(1 for result in evaluated if result.values.get(name) is None)
            for name in names
        },
        "state": state if evaluated else None,
        "values": values,
        "distribution": {
            name: distribution(
                [value for result in evaluated if (value := result.values.get(name)) is not None]
            )
            for name in names
        },
    }


def distribution(values: list[float]) -> dict[str, float] | None:
    """Minimum, 10th percentile, median, 90th percentile and maximum, or `None` if empty."""
    if not values:
        return None
    ordered = sorted(values)
    return {name: percentile(ordered, rank) for name, rank in PERCENTILES.items()}


def percentile(ordered: list[float], rank: float) -> float:
    """Linear interpolation between the closest ranks, as `numpy.percentile` does by default."""
    position = (len(ordered) - 1) * rank / 100
    lower = math.floor(position)
    upper = math.ceil(position)
    if lower == upper:
        return ordered[lower]
    fraction = position - lower
    return ordered[lower] + (ordered[upper] - ordered[lower]) * fraction
