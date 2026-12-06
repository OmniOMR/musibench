"""What a metric is, for the rest of Musibench (docs/metrics-api.md).

A metric is a class whose declarations are class attributes, so that the
registry can list them and evaluation can choose bindings without running
anything, and without importing the libraries the metric computes with.

So far this holds only the declarations, which `musibench metrics` needs. The
base class that merges states and the exceptions a metric raises about its
files come with evaluation (step 3 of docs/architecture.md#implementation-order).
"""

from dataclasses import dataclass
from pathlib import Path
from typing import Any, ClassVar, Literal, Protocol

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


class Metric(Protocol):
    """A metric implementing docs/metrics-api.md."""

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

    def evaluate_sample(
        self, gold: Path, pred: Path | None
    ) -> tuple[State, Diagnostics | None]: ...

    def merge(self, states: list[State]) -> State: ...

    def finalize(self, state: State) -> dict[str, float | None]: ...

    def size(self, state: State) -> float: ...
