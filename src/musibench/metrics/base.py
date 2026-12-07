"""What a metric is, for the rest of Musibench (docs/metrics-api.md).

A metric is a class whose declarations are class attributes, so that the
registry can list them and evaluation can choose bindings without running
anything, and without importing the libraries the metric computes with: those
are imported inside its methods.

A metric gets two file paths and returns a state. It knows nothing about
prediction folders, hashes, failures being counted or where its results go
(docs/architecture.md#the-metric-protocol). It tells the framework about its
files only by raising `PredictionUnreadable` or `GoldUnusable`.
"""

from dataclasses import dataclass
from numbers import Real
from pathlib import Path
from typing import Any, ClassVar, Literal, Protocol, runtime_checkable

State = dict[str, Any]
"""JSON-serializable. Sums of numbers for every metric so far."""

Diagnostics = dict[str, Any]
"""JSON-serializable per-sample details for reports."""


@dataclass(frozen=True)
class ValueSpec:
    """One named value a metric yields."""

    name: str
    """The key in `values`, e.g. `NED`."""

    short_name: str
    """The report's column name, e.g. `NED`."""

    unit: Literal["fraction", "seconds", "count"]
    better: Literal["lower", "higher"]


class MetricDeclaration(Protocol):
    """What every metric declares and how its states add up, pseudo-metrics included."""

    NAME: ClassVar[str]
    """E.g. `omr-ned`; specific to the representation it compares."""

    VERSION: ClassVar[str]
    """The implementation version, bumped whenever the values may change."""

    KIND: ClassVar[Literal["comparison", "introspection"]]
    GOLD_FILES: ClassVar[tuple[str, ...]]
    PREDICTED_FILES: ClassVar[tuple[str, ...]]

    VALUES: ClassVar[tuple[ValueSpec, ...]]
    """The first one is the primary value."""

    DESCRIPTION: ClassVar[str]
    SIZE_DESCRIPTION: ClassVar[str]

    DEPENDENCIES: ClassVar[tuple[str, ...]]
    """Distributions whose versions go to `binding.json`."""

    def merge(self, states: list[State]) -> State: ...

    def finalize(self, state: State) -> dict[str, float | None]: ...

    def size(self, state: State) -> float: ...


class Metric(MetricDeclaration, Protocol):
    """A metric comparing a gold file with a predicted file (docs/metrics-api.md)."""

    def evaluate_sample(self, gold: Path, pred: Path | None) -> tuple[State, Diagnostics | None]:
        """The state of one sample, and optional diagnostics for reports.

        `pred` is `None` when the predicted file is missing, and the state is
        then that of an empty prediction. Raises `PredictionUnreadable` or
        `GoldUnusable` about the files; any other exception is a bug.
        """
        ...


class PredictionUnreadable(Exception):
    """The predicted file cannot be parsed.

    The framework then evaluates the sample as an empty prediction, by calling
    `evaluate_sample(gold, None)`, and records it as `failed`, `cannot parse`,
    with the message as its error.
    """


class GoldUnusable(Exception):
    """The gold file exists, but the metric cannot evaluate it.

    The sample is recorded as `skipped`, `gold not usable`, like a sample
    without the gold file: the gold is the dataset's responsibility, not the
    model's.
    """


class SumMetric:
    """A base for metrics whose state is a dict of sums, nested or not.

    That is every metric so far (docs/metrics-api.md#the-accumulator-interface):
    `merge` adds the numbers up key by key. A metric with another kind of state
    overrides it.
    """

    def merge(self, states: list[State]) -> State:
        merged: State = {}
        for state in states:
            add_into(merged, state)
        return merged


def add_into(total: dict[str, Any], state: dict[str, Any]) -> None:
    """Adds the numbers of `state` into `total`, key by key, recursing into dicts."""
    for key, value in state.items():
        if isinstance(value, dict):
            add_into(total.setdefault(key, {}), value)
        elif isinstance(value, Real) and not isinstance(value, bool):
            total[key] = total.get(key, 0) + value
        else:
            raise TypeError(f"Cannot add up {key!r}: {value!r} is not a number")


def ratio(numerator: float, denominator: float) -> float | None:
    """`numerator / denominator`, or `None` when there is nothing to measure."""
    return None if denominator == 0 else numerator / denominator


# === report support (docs/metrics-api.md#report-support) ===


@dataclass(frozen=True)
class Image:
    """A figure the metric drew itself."""

    caption: str
    data: bytes
    media_type: Literal["image/png", "image/jpeg", "image/svg+xml"]


@dataclass(frozen=True)
class ScoreToRender:
    """A score the report renders with MuseScore, together with those of the other cards."""

    caption: str
    musicxml: str


@dataclass(frozen=True)
class Alignment:
    """Two token sequences aligned pair by pair, which the report lays out as text."""

    caption: str
    pairs: tuple[tuple[str | None, str | None], ...]
    """`(gold, predicted)`: equal or substituted, `(gold, None)` deleted, `(None, predicted)`
    inserted."""


Figure = Image | ScoreToRender | Alignment


@dataclass(frozen=True)
class SampleView:
    """What `render_sample` draws for one card of *Samples to look at*."""

    figures: tuple[Figure, ...]
    lines: tuple[str, ...]
    """A few lines saying what the metric found wrong."""


Cell = str | int | float | None
"""Text, or a number the report formats and aligns to the right (`None` is `—`)."""


@dataclass(frozen=True)
class Table:
    """One table of *Metric-specific analyses*, built by `analyze`."""

    title: str
    columns: tuple[str, ...]
    rows: tuple[tuple[Cell, ...], ...]
    note: str | None = None


@runtime_checkable
class RendersSamples(Protocol):
    """A metric that draws its samples for the report's cards."""

    def render_sample(
        self, gold: Path, pred: Path | None, diagnostics: Diagnostics | None
    ) -> SampleView: ...


@runtime_checkable
class Analyzes(Protocol):
    """A metric with its own tables in the report."""

    def analyze(self, diagnostics: list[Diagnostics]) -> list[Table]: ...
