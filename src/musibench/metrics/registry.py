"""The list of metrics Musibench knows.

Each entry names the module and class that implement a metric, and the module
is imported only when the metric is used. A metric module keeps its heavy
libraries (music21, musicdiff, lmx, zss) inside its methods, so loading a
metric to read its declarations is cheap, and `musibench metrics` answers
immediately.

The pseudo-metrics *header-normalization*, *failures* and *time* are listed
here too, marked as always computed. They come last, which is where reports put
them.
"""

import importlib
from dataclasses import dataclass

from .base import MetricDeclaration


@dataclass(frozen=True)
class RegisteredMetric:
    """A metric by name, with where its implementation is."""

    name: str
    module: str
    """Absolute module name, e.g. `musibench.metrics.omr_ned`."""

    class_name: str

    always_computed: bool = False
    """The pseudo-metrics: computed for every prediction, never chosen with `--metric`."""

    by_default: bool = True
    """Computed without `--metric`. TEDn is not: it is computed only when asked for, because
    of its time and memory (docs/evaluating-a-prediction.md#metrics-computed-only-on-request)."""

    page: str = "metrics-api.md"
    """Its documentation page, relative to `docs/`, which reports link to."""

    def load(self) -> MetricDeclaration:
        """Imports the implementing module and instantiates the metric."""
        module = importlib.import_module(self.module)
        metric: MetricDeclaration = getattr(module, self.class_name)()
        if self.name != metric.NAME:
            raise RuntimeError(
                f"The registry lists {self.module}.{self.class_name} as {self.name!r}, "
                f"but it calls itself {metric.NAME!r}."
            )
        return metric


REGISTRY: tuple[RegisteredMetric, ...] = (
    RegisteredMetric("omr-ned", "musibench.metrics.omr_ned", "OmrNed", page="metrics/omr-ned.md"),
    RegisteredMetric(
        "collabscore-edit-rate",
        "musibench.metrics.collabscore",
        "CollabScoreEditRate",
        page="metrics/collabscore.md",
    ),
    RegisteredMetric("ser-lmx", "musibench.metrics.ser", "SerLmx", page="metrics/ser.md"),
    RegisteredMetric("ser-kern", "musibench.metrics.ser", "SerKern", page="metrics/ser.md"),
    RegisteredMetric(
        "tedn", "musibench.metrics.tedn", "Tedn", by_default=False, page="metrics/tedn.md"
    ),
    RegisteredMetric(
        "header-normalization",
        "musibench.evaluation.header",
        "HeaderNormalization",
        always_computed=True,
        page="invisible-header-normalization.md",
    ),
    RegisteredMetric("failures", "musibench.metrics.failures", "Failures", always_computed=True),
    RegisteredMetric("time", "musibench.metrics.time", "Time", always_computed=True),
)
"""In the order `musibench metrics` lists them, which is also the order of the report."""


def find(name: str) -> RegisteredMetric | None:
    """The registered metric of this name, if there is one."""
    return next((metric for metric in REGISTRY if metric.name == name), None)
