"""What is up to date and what to compute, for each comparison binding.

A binding is computed from scratch when it has no readable `binding.json`, when
its `metric_version` is not the installed metric's, when the version of the
invisible header normalization its predicted files go through changed, or with
`--recompute`.
Otherwise only the samples that are not in `samples.jsonl`, or whose gold or
predicted file changed since (by SHA-256), are computed again
(docs/evaluating-a-prediction.md#evaluating-again).
"""

import hashlib
from dataclasses import dataclass, field
from pathlib import Path

from ..metrics.base import MetricDeclaration
from ..prediction.folder import PredictionFolder
from ..samples import GoldSample, SampleId, SampleSelection
from .aggregate import aggregate
from .bindings import MetricBinding
from .store import BindingStore, SampleResult


@dataclass(frozen=True)
class Task:
    """One sample of one binding to compute."""

    sample: GoldSample
    gold: Path | None
    """`None` when the sample has no gold file."""

    predicted: Path | None
    """`None` when the predicted file is missing."""

    gold_sha256: str | None
    predicted_sha256: str | None


@dataclass
class BindingPlan:
    binding: MetricBinding
    metric: MetricDeclaration
    store: BindingStore
    from_scratch: bool
    reason: str | None
    """Why it is computed from scratch, for the console: `new`, `--recompute`, …"""

    results: dict[SampleId, SampleResult]
    """Results that are up to date; computed results are added as they come."""

    tasks: list[Task] = field(default_factory=list)

    needs_writing: bool = False
    """Whether the binding folder changes at all."""

    normalization_version: str | None = None
    """The version of the header normalization the predicted files go through, if any."""

    normalized: Path | None = None
    """The `pages/` folder of the normalized predicted files, which replace the model's own."""


def plan_binding(
    binding: MetricBinding,
    metric: MetricDeclaration,
    folder: PredictionFolder,
    selection: SampleSelection,
    recompute: bool,
    normalization_version: str | None = None,
) -> BindingPlan:
    """What to compute for one binding that compares files of the samples.

    `normalization_version` is that of the header normalization when the
    binding compares MusicXML with MusicXML.
    """
    assert binding.gold_file is not None
    store = BindingStore(folder.metrics_path / binding.folder_name, selection.level)
    record = store.read_record()

    reason: str | None = None
    if recompute:
        reason = "--recompute"
    elif record is None:
        reason = "corrupted" if store.path.exists() else "new"
    elif record.metric_version != metric.VERSION:
        reason = f"metric version {record.metric_version} is stale, now {metric.VERSION}"
    elif record.header_normalization_version != normalization_version:
        stale = record.header_normalization_version or "none"
        reason = f"header normalization {stale} is stale, now {normalization_version or 'none'}"

    existing = {} if reason is not None else store.read_samples()
    plan = BindingPlan(binding, metric, store, reason is not None, reason, {})
    plan.normalization_version = normalization_version

    for sample in selection.samples:
        gold = sample.folder / binding.gold_file
        predicted = folder.predicted_file(sample.id, binding.predicted_file)
        gold_sha256 = sha256(gold)
        predicted_sha256 = sha256(predicted)
        old = existing.get(sample.id)
        if (
            old is not None
            and old.gold_sha256 == gold_sha256
            and old.predicted_sha256 == predicted_sha256
        ):
            plan.results[sample.id] = old
        else:
            plan.tasks.append(
                Task(
                    sample=sample,
                    gold=gold if gold_sha256 is not None else None,
                    predicted=predicted if predicted_sha256 is not None else None,
                    gold_sha256=gold_sha256,
                    predicted_sha256=predicted_sha256,
                )
            )

    selected = {sample.id for sample in selection.samples}
    plan.needs_writing = (
        plan.from_scratch
        or bool(plan.tasks)
        or record is None
        or not record.complete
        or set(existing) != selected
        or aggregates_changed(store, metric, list(plan.results.values()), selection)
    )
    return plan


def aggregates_changed(
    store: BindingStore,
    metric: MetricDeclaration,
    results: list[SampleResult],
    selection: SampleSelection,
) -> bool:
    """Whether `aggregates.json` differs from what the results give now, e.g. new metadata.

    `results` are in sample order.
    """
    return store.read_aggregates() != aggregate(metric, results, selection.scores)


def sha256(path: Path) -> str | None:
    """The SHA-256 of a file, or `None` if it does not exist."""
    if not path.is_file():
        return None
    digest = hashlib.sha256()
    with path.open("rb") as file:
        for chunk in iter(lambda: file.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()
