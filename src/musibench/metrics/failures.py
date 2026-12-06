"""The *failures* pseudo-metric: samples whose predicted file is missing or unparseable.

It has one binding per output file of the prediction, and is computed by the
evaluation itself from the presence of the file, `execution.json` and the parse
errors recorded by the other bindings reading the file
(docs/metrics-api.md#failures). So it has no `evaluate_sample`.
"""

from typing import ClassVar, Literal

from .base import State, SumMetric, ValueSpec, ratio


class Failures(SumMetric):
    NAME: ClassVar[str] = "failures"
    VERSION: ClassVar[str] = "1.0.0"
    KIND: ClassVar[Literal["comparison", "introspection"]] = "comparison"
    GOLD_FILES: ClassVar[tuple[str, ...]] = ()
    PREDICTED_FILES: ClassVar[tuple[str, ...]] = ()
    VALUES: ClassVar[tuple[ValueSpec, ...]] = (
        ValueSpec("failed", "failed", "count", "lower"),
        ValueSpec("rate", "failure rate", "fraction", "lower"),
    )
    DESCRIPTION: ClassVar[str] = (
        "Samples whose predicted file is missing, or cannot be parsed by a metric reading it."
    )
    SIZE_DESCRIPTION: ClassVar[str] = "one per sample"
    DEPENDENCIES: ClassVar[tuple[str, ...]] = ()

    @staticmethod
    def state(failed: bool) -> State:
        return {"failed": int(failed), "samples": 1}

    def finalize(self, state: State) -> dict[str, float | None]:
        return {
            "failed": float(state["failed"]),
            "rate": ratio(state["failed"], state["samples"]),
        }

    def size(self, state: State) -> float:
        return float(state["samples"])
