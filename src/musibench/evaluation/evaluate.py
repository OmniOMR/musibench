"""The steps of `musibench evaluate`, from checking the folder to writing `metrics/`.

See docs/architecture.md#evaluation. The summary printed at the end is read
back from `metrics/` by `console.py`, like the report will be.
"""

from collections.abc import Callable
from dataclasses import dataclass

from ..metrics.registry import find
from ..prediction.check import CheckReport, check_prediction
from ..prediction.folder import PredictionFolder
from ..samples import SampleSelection
from ..workspace import Workspace
from .bindings import HEADER_NORMALIZATION, MetricBinding, choose_bindings
from .header import PAGES_FOLDER, HeaderNormalization
from .header import VERSION as NORMALIZATION_VERSION
from .plan import BindingPlan, plan_binding
from .run import Progress, compute_comparisons, compute_failures, compute_header, compute_time
from .store import BindingStore


@dataclass
class Evaluation:
    """What an evaluation did, for the console."""

    report: CheckReport
    bindings: list[MetricBinding]
    plans: list[BindingPlan]
    """Of the comparison bindings."""

    header: BindingPlan | None
    """Of *header-normalization*, when it applies to the prediction."""


def evaluate(
    folder: PredictionFolder,
    workspace: Workspace,
    requested: list[str] | None,
    recompute: bool,
    jobs: int,
    announce: Callable[[Evaluation], None] = lambda evaluation: None,
    progress: Progress = lambda finished, total: None,
) -> Evaluation:
    """Evaluates a prediction folder.

    Raises `PredictionUnusable` when the folder cannot be evaluated,
    `BindingError` for a `--metric` that does not apply, and `MetricBug`.
    `announce` is called once the plan is known, before anything is computed.
    """
    report = check_prediction(folder, workspace)
    selection = report.selection
    bindings = choose_bindings(requested, report.manifest.output_files, gold_file_names(selection))

    header = next(
        (
            plan_binding(binding, HeaderNormalization(), folder, selection, recompute)
            for binding in bindings
            if binding.metric == HEADER_NORMALIZATION
        ),
        None,
    )
    plans = []
    for binding in bindings:
        if not binding.is_pseudo:
            entry = find(binding.metric)
            assert entry is not None
            normalized = binding.is_normalized
            plan = plan_binding(
                binding,
                entry.load(),
                folder,
                selection,
                recompute,
                NORMALIZATION_VERSION if normalized else None,
            )
            if normalized and header is not None:
                plan.normalized = header.store.path / PAGES_FOLDER
            plans.append(plan)

    evaluation = Evaluation(report, bindings, plans, header)
    announce(evaluation)
    if header is not None:
        compute_header(header, selection, jobs, progress)
    compute_comparisons(plans, selection, jobs, progress)

    for binding in bindings:
        if binding.metric == "failures":
            compute_failures(binding, folder, selection, readers(binding, plans, folder))
        elif binding.metric == "time":
            compute_time(binding, folder, selection)
    return evaluation


def gold_file_names(selection: SampleSelection) -> set[str]:
    """The names of the files that some selected gold sample has."""
    names: set[str] = set()
    for sample in selection.samples:
        names.update(path.name for path in sample.folder.iterdir() if path.is_file())
    return names


def readers(
    failures: MetricBinding, plans: list[BindingPlan], folder: PredictionFolder
) -> list[tuple[str, BindingStore]]:
    """The comparison bindings reading the file of a *failures* binding.

    Those of this evaluation come first, in their order, then any other
    binding folder in `metrics/` that reads the same file, by folder name: a
    file that one metric cannot parse fails, whichever metric was asked for.
    """
    found = [
        (plan.binding.metric, plan.store)
        for plan in plans
        if plan.binding.predicted_file == failures.predicted_file
    ]
    known = {store.path for _, store in found}
    for path in folder.binding_folders():
        if path in known:
            continue
        store = BindingStore(path, folder.level)
        record = store.read_record()
        if (
            record is not None
            and record.gold_file is not None
            and record.metric != HEADER_NORMALIZATION
            and record.predicted_file == failures.predicted_file
        ):
            found.append((record.metric, store))
    return found
