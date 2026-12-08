"""Metric bindings: a metric applied to a concrete pair of files, and choosing them.

A binding is *(metric, gold file, predicted file)* (see *MetricBinding* in
docs/domain-model.md). Which ones an evaluation computes comes from `--metric`
or, by default, from the output files of the prediction and the metrics
computed by default
(docs/architecture.md#evaluation, docs/evaluating-a-prediction.md#choose-the-metrics-yourself).
The pseudo-metrics are always added: *header-normalization* for a MusicXML
output with MusicXML gold, *failures* once per output file, *time* once for the
prediction.
"""

from collections.abc import Collection
from dataclasses import dataclass

from ..metrics.base import MetricDeclaration
from ..metrics.registry import REGISTRY, RegisteredMetric, find

EXECUTION_FILE = "execution.json"

HEADER_NORMALIZATION = "header-normalization"
MUSICXML = "transcription.musicxml"


@dataclass(frozen=True)
class MetricBinding:
    metric: str
    gold_file: str | None
    """`None` for *failures* and *time*, which read no gold."""

    predicted_file: str

    @property
    def folder_name(self) -> str:
        """`{metric}__{gold file}__{predicted file}`, `{pseudo-metric}__{file}` or `time`."""
        if self.metric == "time":
            return "time"
        if self.is_pseudo:
            return f"{self.metric}__{self.predicted_file}"
        return f"{self.metric}__{self.gold_file}__{self.predicted_file}"

    @property
    def is_pseudo(self) -> bool:
        return self.gold_file is None or self.metric == HEADER_NORMALIZATION

    @property
    def is_normalized(self) -> bool:
        """Whether its predicted files go through the invisible header normalization."""
        return not self.is_pseudo and self.gold_file == MUSICXML and self.predicted_file == MUSICXML

    def __str__(self) -> str:
        if self.metric == HEADER_NORMALIZATION:
            return f"{self.metric} ({self.predicted_file})"
        if self.is_pseudo:
            return self.folder_name
        return f"{self.metric} (gold {self.gold_file} vs. predicted {self.predicted_file})"


class BindingError(Exception):
    """A `--metric` that cannot be bound to this prediction."""


def choose_bindings(
    requested: list[str] | None,
    output_files: Collection[str],
    gold_files: Collection[str],
) -> list[MetricBinding]:
    """The bindings to compute, comparison ones first in order, then the pseudo-metrics.

    `requested` holds the `--metric` options (`metric`, `metric:gold` or
    `metric:gold:predicted`), or `None` for every metric computed by default
    that applies.
    `gold_files` are the file names some selected gold sample has, used to
    pick a gold file when none is given. Raises `BindingError`.
    """
    bindings: list[MetricBinding] = []
    if requested is None:
        for entry in REGISTRY:
            if entry.by_default and not entry.always_computed:
                bindings.extend(bind(entry.load(), None, None, output_files, gold_files))
    else:
        for option in requested:
            name, gold, predicted = parse_metric_option(option)
            entry = registered(name)
            found = bind(entry.load(), gold, predicted, output_files, gold_files)
            if not found:
                accepted = ", ".join(entry.load().PREDICTED_FILES)
                raise BindingError(
                    f"{name} accepts none of the output files of the prediction "
                    f"({', '.join(output_files)}): it reads {accepted}"
                )
            bindings.extend(found)

    unique = list(dict.fromkeys(bindings))
    if MUSICXML in output_files and MUSICXML in gold_files:
        unique.append(MetricBinding(HEADER_NORMALIZATION, MUSICXML, MUSICXML))
    unique.extend(MetricBinding("failures", None, name) for name in output_files)
    unique.append(MetricBinding("time", None, EXECUTION_FILE))
    return unique


def parse_metric_option(option: str) -> tuple[str, str | None, str | None]:
    """`metric[:gold-file[:predicted-file]]` as its three parts."""
    parts = option.split(":")
    if len(parts) > 3 or not all(parts):
        raise BindingError(
            f"--metric {option!r} is not metric, metric:gold-file "
            "or metric:gold-file:predicted-file"
        )
    name = parts[0]
    gold = parts[1] if len(parts) > 1 else None
    predicted = parts[2] if len(parts) > 2 else None
    return name, gold, predicted


def registered(name: str) -> RegisteredMetric:
    entry = find(name)
    if entry is None:
        available = ", ".join(e.name for e in REGISTRY if not e.always_computed)
        raise BindingError(f"There is no metric {name!r}. The metrics are: {available}.")
    if entry.always_computed:
        raise BindingError(f"{name} is always computed, so it cannot be chosen with --metric.")
    return entry


def bind(
    metric: MetricDeclaration,
    gold: str | None,
    predicted: str | None,
    output_files: Collection[str],
    gold_files: Collection[str],
) -> list[MetricBinding]:
    """The bindings of one metric: one per accepted output file, unless one is named."""
    if gold is not None and gold not in metric.GOLD_FILES:
        raise BindingError(
            f"{metric.NAME} does not read the gold file {gold}: "
            f"it reads {', '.join(metric.GOLD_FILES)}"
        )
    if predicted is not None:
        if predicted not in metric.PREDICTED_FILES:
            raise BindingError(
                f"{metric.NAME} does not read the predicted file {predicted}: "
                f"it reads {', '.join(metric.PREDICTED_FILES)}"
            )
        if predicted not in output_files:
            raise BindingError(
                f"{predicted} is not an output file of the prediction ({', '.join(output_files)})"
            )
        candidates = [predicted]
    else:
        candidates = [name for name in output_files if name in metric.PREDICTED_FILES]

    return [
        MetricBinding(
            metric.NAME,
            gold if gold is not None else choose_gold(metric, name, gold_files),
            name,
        )
        for name in candidates
    ]


def choose_gold(metric: MetricDeclaration, predicted: str, gold_files: Collection[str]) -> str:
    """The same file name as the prediction, or else the first accepted gold the dataset has.

    If the dataset has none of the accepted gold files, the same file name (or
    the first accepted one) is chosen anyway, so that the binding shows every
    sample as skipped for missing gold rather than disappearing.
    """
    preferred = [predicted] if predicted in metric.GOLD_FILES else []
    candidates = preferred + [name for name in metric.GOLD_FILES if name not in preferred]
    return next((name for name in candidates if name in gold_files), candidates[0])
