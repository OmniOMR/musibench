"""Computing the bindings and writing `metrics/` as samples finish.

The invisible header normalization comes first, in a process pool, because the
MusicXML bindings read the files it writes. Then the comparison bindings, as
one flat list of *(binding, sample)* tasks in the pool
(docs/architecture.md#evaluation). A worker imports
a metric's libraries when it first needs them and keeps them, and the tasks are
sorted by binding, the largest gold files first, so that a long sample does not
start last. Then *failures* and *time*, which only read files, in this process.

Everything that is the same for all metrics is here: a missing gold file is
`skipped`, a missing predicted file is evaluated as an empty prediction and
`failed`, and the two exceptions of the metric protocol become the matching
statuses. Any other exception is a bug in the metric and stops the evaluation.
"""

import functools
import multiprocessing
import signal
import traceback
from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from importlib import metadata
from pathlib import Path

from ..metrics.base import (
    Diagnostics,
    GoldUnusable,
    Metric,
    MetricDeclaration,
    PredictionUnreadable,
    State,
)
from ..metrics.failures import Failures
from ..metrics.registry import find
from ..metrics.time import Time
from ..prediction.folder import InvalidExecution, PredictionFolder
from ..prediction.manifest import format_timestamp
from ..samples import SampleId, SampleSelection, Score
from ..version import package_version
from .aggregate import aggregate
from .bindings import MetricBinding
from .header import PAGES_FOLDER, HeaderOutcome, normalize_sample
from .plan import BindingPlan, Task, sha256
from .store import BindingRecord, BindingStore, SampleResult, Status

Progress = Callable[[int, int], None]
"""Called with the number of finished and of all tasks."""


class MetricBug(Exception):
    """A metric raised something other than `PredictionUnreadable` or `GoldUnusable`."""


@dataclass(frozen=True)
class Outcome:
    """What evaluating one sample gave, before it is written."""

    status: Status
    reason: str | None
    error: str | None
    state: State | None
    diagnostics: Diagnostics | None


# === the process pool ===


def parallel[A, R](
    function: Callable[[A], R], arguments: Sequence[A], jobs: int
) -> Iterator[tuple[int, R]]:
    """`(position, function(argument))` for every argument, in the order they finish.

    With one job, or one argument, in this process. `function` must be a
    module-level function, so that the workers can find it.
    """
    if jobs <= 1 or len(arguments) <= 1:
        for position, argument in enumerate(arguments):
            yield position, function(argument)
        return

    pool = multiprocessing.Pool(jobs, initializer=ignore_interrupts)
    try:
        yield from pool.imap_unordered(
            functools.partial(call_indexed, function), enumerate(arguments)
        )
        pool.close()
    finally:
        # on Ctrl+C or a bug, stop the workers rather than wait for their samples
        pool.terminate()
        pool.join()


def call_indexed[A, R](function: Callable[[A], R], item: tuple[int, A]) -> tuple[int, R]:
    position, argument = item
    return position, function(argument)


def ignore_interrupts() -> None:
    """Workers leave Ctrl+C to the main process, which stops them."""
    signal.signal(signal.SIGINT, signal.SIG_IGN)


# === the invisible header normalization ===

HeaderArgument = tuple[Path, Path | None, Path]


def compute_header(
    plan: BindingPlan, selection: SampleSelection, jobs: int, progress: Progress
) -> None:
    """Normalizes the predicted MusicXML files to compute and writes the binding folder."""
    if not plan.needs_writing:
        return
    if plan.from_scratch:
        plan.store.clear()
    plan.store.write_record(binding_record(plan.binding, plan.metric, complete=False))

    pages = plan.store.path / PAGES_FOLDER
    skipped = [task for task in plan.tasks if task.gold is None]
    remote = [task for task in plan.tasks if task.gold is not None]
    for task in skipped:
        normalized_path(pages, task, plan.binding.predicted_file, selection).unlink(missing_ok=True)
        record_header(plan, task, HeaderOutcome("skipped", "no gold", None, None, None))

    arguments: list[HeaderArgument] = []
    for task in remote:
        assert task.gold is not None
        output = normalized_path(pages, task, plan.binding.predicted_file, selection)
        arguments.append((task.gold, task.predicted, output))
    progress(0, len(remote))
    for finished, (position, outcome) in enumerate(
        parallel(normalize_indexed, arguments, jobs), start=1
    ):
        record_header(plan, remote[position], outcome)
        progress(finished, len(remote))
    finish(plan, selection)


def normalize_indexed(argument: HeaderArgument) -> HeaderOutcome:
    gold, predicted, output = argument
    return normalize_sample(gold, predicted, output)


def normalized_path(
    pages: Path, task: Task, predicted_file: str, selection: SampleSelection
) -> Path:
    return pages / task.sample.id.relative_path(selection.level) / predicted_file


def record_header(plan: BindingPlan, task: Task, outcome: HeaderOutcome) -> None:
    result = SampleResult(
        sample=task.sample.id,
        status=outcome.status,
        reason=outcome.reason,
        error=outcome.error,
        state=outcome.state,
        values=values_of(plan.metric, outcome.state),
        size=None if outcome.state is None else plan.metric.size(outcome.state),
        diagnostics=None,
        gold_sha256=task.gold_sha256,
        predicted_sha256=task.predicted_sha256,
        extra={"changes": outcome.changes},
    )
    plan.store.append_sample(result)
    plan.results[task.sample.id] = result


# === comparison bindings ===


def compute_comparisons(
    plans: list[BindingPlan], selection: SampleSelection, jobs: int, progress: Progress
) -> None:
    """Computes every task of the plans and writes their binding folders."""
    for plan in plans:
        if plan.needs_writing:
            if plan.from_scratch:
                plan.store.clear()
            plan.store.write_record(
                binding_record(
                    plan.binding,
                    plan.metric,
                    complete=False,
                    normalization=plan.normalization_version,
                )
            )

    pending = {index: len(plan.tasks) for index, plan in enumerate(plans)}
    for plan in plans:
        if plan.needs_writing and not plan.tasks:
            finish(plan, selection)

    queued = [
        (index, task)
        for index, plan in enumerate(plans)
        for task in sorted(plan.tasks, key=lambda task: -file_size(task.gold))
    ]
    finished = 0
    progress(finished, len(queued))
    for index, task, outcome in run_tasks(plans, queued, jobs, selection):
        plan = plans[index]
        record_outcome(plan, task, outcome)
        finished += 1
        progress(finished, len(queued))
        pending[index] -= 1
        if pending[index] == 0:
            finish(plan, selection)


def run_tasks(
    plans: list[BindingPlan], queued: list[tuple[int, Task]], jobs: int, selection: SampleSelection
) -> Iterator[tuple[int, Task, Outcome]]:
    """The outcomes of the tasks, in the order they finish."""
    # A sample without gold is skipped without asking the metric.
    remote: list[tuple[int, Task]] = []
    for index, task in queued:
        if task.gold is None:
            yield index, task, Outcome("skipped", "no gold", None, None, None)
        else:
            remote.append((index, task))

    arguments: list[TaskArgument] = []
    for index, task in remote:
        assert task.gold is not None
        plan = plans[index]
        module, class_name = metric_location(plan.binding)
        predicted = task.predicted
        if predicted is not None and plan.normalized is not None:
            # the normalized file, where the header normalization changed the prediction
            normalized = normalized_path(
                plan.normalized, task, plan.binding.predicted_file, selection
            )
            predicted = normalized if normalized.is_file() else predicted
        arguments.append((module, class_name, str(task.sample.id), task.gold, predicted))

    for position, outcome in parallel(evaluate_task, arguments, jobs):
        index, task = remote[position]
        yield index, task, outcome


def metric_location(binding: MetricBinding) -> tuple[str, str]:
    entry = find(binding.metric)
    assert entry is not None
    return entry.module, entry.class_name


# Each worker keeps the metrics it has loaded, and so their imported libraries.
_loaded: dict[tuple[str, str], Metric] = {}

TaskArgument = tuple[str, str, str, Path, Path | None]


def evaluate_task(argument: TaskArgument) -> Outcome:
    """Evaluates one sample with one metric, turning its exceptions into statuses."""
    module, class_name, sample, gold, predicted = argument
    key = (module, class_name)
    if key not in _loaded:
        import importlib

        _loaded[key] = getattr(importlib.import_module(module), class_name)()
    metric = _loaded[key]

    try:
        try:
            state, diagnostics = metric.evaluate_sample(gold, predicted)
        except PredictionUnreadable as unreadable:
            state, diagnostics = metric.evaluate_sample(gold, None)
            return Outcome("failed", "cannot parse", str(unreadable), state, diagnostics)
    except GoldUnusable as unusable:
        return Outcome("skipped", "gold not usable", str(unusable), None, None)
    except Exception as error:
        raise MetricBug(
            f"The metric {metric.NAME} crashed on the sample {sample} "
            f"(gold {gold}, predicted {predicted}). This is a bug in the metric, "
            f"not a problem of the prediction:\n\n{traceback.format_exc()}"
        ) from error

    if predicted is None:
        return Outcome("failed", "missing file", None, state, diagnostics)
    return Outcome("ok", None, None, state, diagnostics)


def record_outcome(plan: BindingPlan, task: Task, outcome: Outcome) -> None:
    """Writes a finished sample: its diagnostics and a line appended to `samples.jsonl`."""
    sample = task.sample.id
    result = SampleResult(
        sample=sample,
        status=outcome.status,
        reason=outcome.reason,
        error=outcome.error,
        state=outcome.state,
        values=values_of(plan.metric, outcome.state),
        size=None if outcome.state is None else plan.metric.size(outcome.state),
        diagnostics=plan.store.write_diagnostics(sample, outcome.diagnostics),
        gold_sha256=task.gold_sha256,
        predicted_sha256=task.predicted_sha256,
    )
    plan.store.append_sample(result)
    plan.results[sample] = result


def finish(plan: BindingPlan, selection: SampleSelection) -> None:
    """Rewrites `samples.jsonl` in order, writes `aggregates.json`, marks the binding complete."""
    results = [plan.results[sample.id] for sample in selection.samples]
    write_binding(
        plan.store,
        plan.binding,
        plan.metric,
        results,
        selection.scores,
        plan.normalization_version,
    )


# === the pseudo-metrics ===


def compute_failures(
    binding: MetricBinding,
    folder: PredictionFolder,
    selection: SampleSelection,
    readers: list[tuple[str, BindingStore]],
) -> bool:
    """*failures* of one predicted file.

    `readers` are the metric names and folders of the bindings reading the
    file; the reason of a sample is that of the first one that failed on it.
    Returns whether the binding folder was written (it is left alone when
    nothing changed).
    """
    metric = Failures()
    errors_of = [(name, store.read_samples()) for name, store in readers]

    results = []
    for sample in selection.samples:
        predicted_sha256 = sha256(folder.predicted_file(sample.id, binding.predicted_file))
        errors: dict[str, str] = {}
        execution_error = read_execution_error(folder, sample.id)
        if execution_error:
            errors["execution"] = execution_error

        reason = "missing file" if predicted_sha256 is None else None
        for name, samples in errors_of:
            result = samples.get(sample.id)
            if (
                result is not None
                and result.reason == "cannot parse"
                and result.predicted_sha256 == predicted_sha256
            ):
                reason = reason or "cannot parse"
                errors.setdefault(name, str(result.error))

        state = Failures.state(failed=reason is not None)
        results.append(
            SampleResult(
                sample=sample.id,
                status="ok" if reason is None else "failed",
                reason=reason,
                error=errors if reason is not None and errors else None,
                state=state,
                values=metric.finalize(state),
                size=metric.size(state),
                diagnostics=None,
                gold_sha256=None,
                predicted_sha256=predicted_sha256,
            )
        )
    store = BindingStore(folder.metrics_path / binding.folder_name, selection.level)
    return write_if_changed(store, binding, metric, results, selection.scores)


def compute_time(
    binding: MetricBinding, folder: PredictionFolder, selection: SampleSelection
) -> bool:
    """*time* from the `execution.json` files; returns whether the folder was written."""
    metric = Time()
    results = []
    for sample in selection.samples:
        path = folder.execution_path(sample.id)
        try:
            execution = folder.read_execution(sample.id)
        except InvalidExecution:
            execution = None
        state = Time.state(None if execution is None else execution.seconds)
        results.append(
            SampleResult(
                sample=sample.id,
                status="ok",
                reason=None,
                error=None,
                state=state,
                values=metric.finalize(state),
                size=metric.size(state),
                diagnostics=None,
                gold_sha256=None,
                predicted_sha256=sha256(path),
            )
        )
    store = BindingStore(folder.metrics_path / binding.folder_name, selection.level)
    return write_if_changed(store, binding, metric, results, selection.scores)


def read_execution_error(folder: PredictionFolder, sample: SampleId) -> str | None:
    try:
        execution = folder.read_execution(sample)
    except InvalidExecution:
        return None
    return None if execution is None else execution.error


def write_if_changed(
    store: BindingStore,
    binding: MetricBinding,
    metric: MetricDeclaration,
    results: list[SampleResult],
    scores: Mapping[str, Score],
) -> bool:
    """Writes the binding unless the same results and aggregates are already there, complete."""
    record = store.read_record()
    if (
        record is not None
        and record.complete
        and record.metric_version == metric.VERSION
        and list(store.read_samples().values()) == results
        and store.read_aggregates() == aggregate(metric, results, scores)
    ):
        return False
    store.clear()
    write_binding(store, binding, metric, results, scores)
    return True


# === writing ===


def write_binding(
    store: BindingStore,
    binding: MetricBinding,
    metric: MetricDeclaration,
    results: list[SampleResult],
    scores: Mapping[str, Score],
    normalization: str | None = None,
) -> None:
    """The last step of a binding: `samples.jsonl`, `aggregates.json`, complete `binding.json`."""
    store.write_samples(results)
    store.write_aggregates(aggregate(metric, results, scores))
    store.write_record(binding_record(binding, metric, complete=True, normalization=normalization))


def binding_record(
    binding: MetricBinding,
    metric: MetricDeclaration,
    complete: bool,
    normalization: str | None = None,
) -> BindingRecord:
    return BindingRecord(
        metric=metric.NAME,
        metric_version=metric.VERSION,
        kind=metric.KIND,
        gold_file=binding.gold_file,
        predicted_file=binding.predicted_file,
        description=metric.DESCRIPTION,
        size_description=metric.SIZE_DESCRIPTION,
        values=metric.VALUES,
        dependencies={name: installed_version(name) for name in metric.DEPENDENCIES},
        musibench_version=package_version(),
        evaluated_at=format_timestamp(datetime.now(UTC)),
        complete=complete,
        header_normalization_version=normalization,
    )


def values_of(metric: MetricDeclaration, state: State | None) -> dict[str, float | None]:
    if state is None:
        return {value.name: None for value in metric.VALUES}
    return metric.finalize(state)


def installed_version(distribution: str) -> str | None:
    try:
        return metadata.version(distribution)
    except metadata.PackageNotFoundError:
        return None


def file_size(path: Path | None) -> int:
    return 0 if path is None else path.stat().st_size
