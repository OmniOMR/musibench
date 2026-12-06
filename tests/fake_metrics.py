"""Metrics for testing the evaluation, importable by its worker processes."""

from pathlib import Path
from typing import ClassVar, Literal

from musibench.metrics.base import Diagnostics, State, SumMetric, ValueSpec


class Crashing(SumMetric):
    """A metric with a bug: it divides by zero on every sample."""

    NAME: ClassVar[str] = "crashing"
    VERSION: ClassVar[str] = "1.0.0"
    KIND: ClassVar[Literal["comparison", "introspection"]] = "comparison"
    GOLD_FILES: ClassVar[tuple[str, ...]] = ("transcription.musicxml",)
    PREDICTED_FILES: ClassVar[tuple[str, ...]] = ("transcription.musicxml",)
    VALUES: ClassVar[tuple[ValueSpec, ...]] = (ValueSpec("x", "x", "fraction", "lower"),)
    DESCRIPTION: ClassVar[str] = "Crashes."
    SIZE_DESCRIPTION: ClassVar[str] = "nothing"
    DEPENDENCIES: ClassVar[tuple[str, ...]] = ()

    def evaluate_sample(self, gold: Path, pred: Path | None) -> tuple[State, Diagnostics | None]:
        return {"x": 1 / 0}, None

    def finalize(self, state: State) -> dict[str, float | None]:
        return {"x": state["x"]}

    def size(self, state: State) -> float:
        return 1.0
