"""The list of metrics Musibench knows.

Each entry names the module and class that implement a metric, and the module
is imported only when the metric is used. A metric module keeps its heavy
libraries (music21, musicdiff, lmx, zss) inside its methods, so loading a
metric to read its declarations is cheap, and `musibench metrics` answers
immediately.

The pseudo-metrics *failures* and *time* will be listed here too, marked as
always computed. No metric is implemented yet: they arrive from step 3 of
docs/architecture.md#implementation-order.
"""

import importlib
from dataclasses import dataclass

from .base import Metric


@dataclass(frozen=True)
class RegisteredMetric:
    """A metric by name, with where its implementation is."""

    name: str
    module: str
    """Absolute module name, e.g. `musibench.metrics.omr_ned`."""

    class_name: str

    always_computed: bool = False
    """The pseudo-metrics: computed for every prediction, never chosen with `--metric`."""

    def load(self) -> Metric:
        """Imports the implementing module and instantiates the metric."""
        module = importlib.import_module(self.module)
        metric: Metric = getattr(module, self.class_name)()
        if self.name != metric.NAME:
            raise RuntimeError(
                f"The registry lists {self.module}.{self.class_name} as {self.name!r}, "
                f"but it calls itself {metric.NAME!r}."
            )
        return metric


REGISTRY: tuple[RegisteredMetric, ...] = ()
"""In the order `musibench metrics` lists them, which is also the order of the report."""


def find(name: str) -> RegisteredMetric | None:
    """The registered metric of this name, if there is one."""
    return next((metric for metric in REGISTRY if metric.name == name), None)
