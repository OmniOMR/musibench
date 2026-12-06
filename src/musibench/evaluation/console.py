"""What `musibench evaluate` prints: the plan, and the summary read back from `metrics/`.

The summary has the form of the example in docs/evaluating-a-prediction.md#evaluate:
one entry per comparison binding with its micro-averaged values, then one line
for *header-normalization* if it applies, one for *failures* and one for *time*,
and a reminder when the header normalization rewrote predictions.
"""

from typing import Any

from ..metrics.base import ValueSpec
from ..prediction.check import describe_split, plural
from ..prediction.cli_runner import format_seconds
from ..prediction.folder import PredictionFolder
from .bindings import HEADER_NORMALIZATION, MetricBinding
from .evaluate import Evaluation
from .plan import BindingPlan
from .store import BindingRecord, BindingStore

GAP = 2


def plan_lines(evaluation: Evaluation) -> list[str]:
    """What will be computed for the header normalization and each comparison binding."""
    lines = []
    if evaluation.header is not None:
        lines.append(plan_line(evaluation.header, "check"))
    for plan in evaluation.plans:
        lines.append(plan_line(plan, "compute"))
    return lines


def plan_line(plan: BindingPlan, verb: str) -> str:
    if not plan.tasks:
        what = "up to date" if not plan.needs_writing else "complete, writing the aggregates"
    else:
        what = f"{plural(len(plan.tasks), 'sample')} to {verb}"
        if plan.from_scratch and plan.reason != "new":
            what += f" ({plan.reason})"
    return f"  {plan.binding}: {what}"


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

    rewritten = 0
    for binding, _, split in loaded:
        if binding.metric == HEADER_NORMALIZATION:
            rewritten += int(split["values"]["normalized"] or 0)
            lines.append(
                HEADER_NORMALIZATION.ljust(width)
                + f"{binding.predicted_file} {normalization_count(split)}"
            )

    failures = [
        f"{binding.predicted_file} {failure_count(split)}"
        for binding, _, split in loaded
        if binding.metric == "failures"
    ]
    lines.append("failures".ljust(width) + "   ".join(failures))

    for binding, _, split in loaded:
        if binding.metric == "time":
            lines.append("time".ljust(width) + time_line(split, len(report.selection.samples)))

    if rewritten:
        lines += [
            "",
            f"The invisible headers of {plural(rewritten, 'predicted MusicXML file')} "
            "were rewritten to the gold's before",
            "comparing, see docs/invisible-header-normalization.md.",
        ]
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


def normalization_count(split: dict[str, Any]) -> str:
    """`61 of 260 samples (clef 41, key 30, time 12)`, and how many were refused."""
    values = split["values"]
    line = f"{int(values['normalized'] or 0)} of {plural(split['samples'], 'sample')}"
    kinds = [f"{kind} {int(values[kind])}" for kind in ("clef", "key", "time") if values[kind]]
    if kinds:
        line += f" ({', '.join(kinds)})"
    if values["refused"]:
        line += f", {int(values['refused'])} could not be normalized"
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
