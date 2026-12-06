"""The *time* pseudo-metric: how long the model took, from `execution.json`.

It has one binding for the whole prediction and is computed by the evaluation
itself (docs/metrics-api.md#time). A sample without a known time does not
count as zero: the metric says which fraction of the samples were timed.
"""

from typing import ClassVar, Literal

from .base import State, SumMetric, ValueSpec, ratio


class Time(SumMetric):
    NAME: ClassVar[str] = "time"
    VERSION: ClassVar[str] = "1.0.0"
    KIND: ClassVar[Literal["comparison", "introspection"]] = "comparison"
    GOLD_FILES: ClassVar[tuple[str, ...]] = ()
    PREDICTED_FILES: ClassVar[tuple[str, ...]] = ("execution.json",)
    VALUES: ClassVar[tuple[ValueSpec, ...]] = (
        ValueSpec("total", "time", "seconds", "lower"),
        ValueSpec("mean", "time per sample", "seconds", "lower"),
        ValueSpec("timed", "timed", "fraction", "higher"),
    )
    DESCRIPTION: ClassVar[str] = (
        "Wall-clock time the model spent on the samples, as recorded in execution.json."
    )
    SIZE_DESCRIPTION: ClassVar[str] = "one per sample"
    DEPENDENCIES: ClassVar[tuple[str, ...]] = ()

    @staticmethod
    def state(seconds: float | None) -> State:
        if seconds is None:
            return {"seconds": 0.0, "timed": 0, "samples": 1}
        return {"seconds": seconds, "timed": 1, "samples": 1}

    def finalize(self, state: State) -> dict[str, float | None]:
        return {
            "total": float(state["seconds"]) if state["timed"] else None,
            "mean": ratio(state["seconds"], state["timed"]),
            "timed": ratio(state["timed"], state["samples"]),
        }

    def size(self, state: State) -> float:
        return float(state["samples"])
