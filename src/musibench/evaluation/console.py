"""What `musibench evaluate` prints: the plan, and the summary read back from `metrics/`.

The summary has the form of the example in docs/evaluating-a-prediction.md#evaluate:
one entry per comparison binding with its micro-averaged values, then one line
for *failures* and one for *time*.
"""

from typing import Any

from ..metrics.base import ValueSpec
from ..prediction.check import describe_split, plural
from ..prediction.cli_runner import format_seconds
from ..prediction.folder import PredictionFolder
from .bindings import MetricBinding
from .evaluate import Evaluation
from .store import BindingRecord, BindingStore

GAP = 2


def plan_lines(evaluation: Evaluation) -> list[str]:
    """What will be computed for each comparison binding."""
    lines = []
    for plan in evaluation.plans:
        if not plan.tasks:
            what = "up to date" if not plan.needs_writing else "complete, writing the aggregates"
        else:
            what = f"{plural(len(plan.tasks), 'sample')} to compute"
            if plan.from_scratch and plan.reason != "new":
                what += f" ({plan.reason})"
        lines.append(f"  {plan.binding}: {what}")
    return lines


def summary_lines(folder: PredictionFolder, evaluation: Evaluation) -> list[str]:
    """The split-level values of every binding, as computed and written."""
    report = evaluation.report
    manifest = report.manifest
    loaded = [(binding, *load(folder, binding)) for binding in evaluation.bindings]
    width = max(len(binding.metric) for binding in evaluation.bindings) + GAP
    indent = " " * width

    lines = [
        f"Evaluated {manifest.model_name} on {manifest.dataset_name} "
        f"({describe_split(manifest)}, {plural(len(report.selection.samples), 'sample')})",
        "",
    ]
    for binding, record, split in loaded:
        if binding.is_pseudo:
            continue
        header = f"gold {binding.gold_file}  vs. predicted {binding.predicted_file}"
        if record.kind == "introspection":
            header += "   (introspection)"
        lines.append(binding.metric.ljust(width) + header)
        lines.append(indent + values_line(record.values, split))

    failures = [
        f"{binding.predicted_file} {failure_count(split)}"
        for binding, _, split in loaded
        if binding.metric == "failures"
    ]
    lines.append("failures".ljust(width) + "   ".join(failures))

    for binding, _, split in loaded:
        if binding.metric == "time":
            lines.append("time".ljust(width) + time_line(split, len(report.selection.samples)))
    return lines


def load(folder: PredictionFolder, binding: MetricBinding) -> tuple[BindingRecord, dict[str, Any]]:
    store = BindingStore(folder.metrics_path / binding.folder_name, folder.level)
    record = store.read_record()
    aggregates = store.read_aggregates()
    assert record is not None and aggregates is not None, f"{binding} was not written"
    split: dict[str, Any] = aggregates["split"]
    return record, split


def values_line(specs: tuple[ValueSpec, ...], split: dict[str, Any]) -> str:
    """`NED 14.21 %`, with the samples left out if there are any."""
    parts = [
        f"{spec.short_name} {format_value(spec, split['values'][spec.name])}" for spec in specs
    ]
    line = "   ".join(parts)
    if split["skipped"]:
        line += f"   ({split['skipped']} of {plural(split['samples'], 'sample')} skipped)"
    return line


def failure_count(split: dict[str, Any]) -> str:
    """`3 (1.15 %)`."""
    rate = split["values"]["rate"]
    return f"{int(split['values']['failed'])} ({format_percent(rate)})"


def time_line(split: dict[str, Any], samples: int) -> str:
    """`total 31 min   7.2 s per sample   (260 of 260 samples timed)`."""
    state = split["state"]
    timed = int(state["timed"]) if state else 0
    coverage = f"({timed} of {plural(samples, 'sample')} timed)"
    if not timed:
        return f"not recorded {coverage}"
    values = split["values"]
    return (
        f"total {format_seconds(values['total'])}   "
        f"{format_seconds(values['mean'])} per sample   {coverage}"
    )


def format_value(spec: ValueSpec, value: float | None) -> str:
    if value is None:
        return "—"
    if spec.unit == "fraction":
        return format_percent(value)
    if spec.unit == "seconds":
        return format_seconds(value)
    return f"{value:g}"


def format_percent(value: float | None) -> str:
    return "—" if value is None else f"{100 * value:.2f} %"
