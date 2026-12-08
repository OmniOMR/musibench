"""Everything a report shows, loaded once from the prediction folder (docs/architecture.md#report).

The sections of the report only read `ReportData`; none of them opens a file.
The bindings come from `metrics/`: only complete ones are shown, in the order
of the evaluation that built the report, then of the registry. Their values
are columns, the comparison values first.
"""

from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from ..evaluation.bindings import HEADER_NORMALIZATION, MUSICXML
from ..evaluation.header import PAGES_FOLDER
from ..evaluation.header import VERSION as NORMALIZATION_VERSION
from ..evaluation.store import BindingRecord, BindingStore, SampleResult
from ..metrics.base import MetricDeclaration, ValueSpec
from ..metrics.registry import REGISTRY, find
from ..prediction.check import CheckReport, check_prediction
from ..prediction.folder import Execution, InvalidExecution, PredictionFolder
from ..prediction.manifest import parse_timestamp
from ..samples import GoldSample, SampleId, Score, SubdivisionLevel
from ..workspace import Workspace


@dataclass
class LoadedBinding:
    """One complete binding folder of `metrics/`."""

    folder_name: str
    record: BindingRecord
    samples: dict[SampleId, SampleResult]
    aggregates: dict[str, Any]
    store: BindingStore
    metric: MetricDeclaration | None
    """The installed implementation, if the metric is still registered."""

    @property
    def split(self) -> dict[str, Any]:
        split: dict[str, Any] = self.aggregates["split"]
        return split

    @property
    def pages(self) -> dict[str, dict[str, Any]]:
        return {page["page"]: page for page in self.aggregates["pages"]}

    @property
    def scores(self) -> dict[Score, dict[str, Any]]:
        """Empty for an `aggregates.json` written before scores were aggregated."""
        return {Score.from_json(score): score for score in self.aggregates.get("scores", [])}

    @property
    def is_normalized(self) -> bool:
        return self.record.gold_file == MUSICXML and self.record.predicted_file == MUSICXML

    def stale_reason(self) -> str | None:
        """Why its values are not what the installed Musibench would compute, if they are not."""
        if self.metric is None:
            return f"{self.record.metric} is not a metric of this Musibench version"
        if self.record.metric_version != self.metric.VERSION:
            return (
                f"{self.record.metric} was computed with metric version "
                f"{self.record.metric_version}, the installed version is {self.metric.VERSION}"
            )
        expected = NORMALIZATION_VERSION if self.is_normalized and self.is_comparison else None
        if self.is_comparison and self.record.header_normalization_version != expected:
            return (
                f"{self.record.metric} was computed with header normalization "
                f"{self.record.header_normalization_version or 'none'}, the installed "
                f"version is {expected or 'none'}"
            )
        return None

    @property
    def is_comparison(self) -> bool:
        """A binding with values in the tables: not a pseudo-metric."""
        return self.record.gold_file is not None and self.record.metric != HEADER_NORMALIZATION


@dataclass(frozen=True)
class Column:
    """One value of one binding: a column of the Summary, Pages and Samples tables."""

    binding: LoadedBinding
    spec: ValueSpec
    label: str
    """The short name, e.g. `NED`, or `NED[mei]` for a metric bound more than once."""

    @property
    def introspection(self) -> bool:
        return self.binding.record.kind == "introspection"

    @property
    def metric(self) -> str:
        return self.binding.record.metric


@dataclass
class ReportData:
    folder: PredictionFolder
    workspace: Workspace
    check: CheckReport
    bindings: list[LoadedBinding]
    """The complete comparison and introspection bindings, in report order."""

    columns: list[Column]
    failures: list[LoadedBinding]
    time: LoadedBinding | None
    header: LoadedBinding | None
    """*header-normalization*, if it applies to the prediction."""

    incomplete: list[BindingRecord]
    executions: dict[SampleId, Execution | None]
    built_at: datetime
    notes: list[str] = field(default_factory=list)
    """Warnings found while building, e.g. that MuseScore is missing."""

    @property
    def manifest(self) -> Any:
        return self.check.manifest

    @property
    def level(self) -> SubdivisionLevel:
        return self.check.selection.level

    @property
    def samples(self) -> list[GoldSample]:
        return self.check.selection.samples

    @property
    def scores(self) -> dict[Score, list[str]]:
        """The pages with samples of each score, in the order of the samples."""
        scores: dict[Score, list[str]] = {}
        for page in dict.fromkeys(sample.id.page for sample in self.samples):
            scores.setdefault(self.check.selection.scores.get(page, Score()), []).append(page)
        return scores

    @property
    def primary(self) -> Column | None:
        """The first comparison value, or the first value at all (docs/report-structure.md)."""
        comparison = [column for column in self.columns if not column.introspection]
        candidates = comparison or self.columns
        return candidates[0] if candidates else None

    def evaluated_at(self) -> datetime | None:
        times = [
            parse_timestamp(binding.record.evaluated_at)
            for binding in [*self.bindings, *self.failures, *filter(None, [self.time])]
        ]
        return max(times) if times else None

    def failed_files(self, sample: SampleId) -> list[str]:
        """The predicted files that failed on a sample."""
        return [
            binding.record.predicted_file
            for binding in self.failures
            if (result := binding.samples.get(sample)) is not None and result.status == "failed"
        ]

    def normalized_file(self, binding: LoadedBinding, sample: SampleId) -> Path | None:
        """The normalized predicted file a MusicXML binding compared, if there is one."""
        if self.header is None or not binding.is_normalized:
            return None
        path = (
            self.header.store.path
            / PAGES_FOLDER
            / sample.relative_path(self.level)
            / binding.record.predicted_file
        )
        return path if path.is_file() else None


def load_report_data(
    folder: PredictionFolder, workspace: Workspace, order: list[str] | None = None
) -> ReportData:
    """Reads the prediction folder. Raises `PredictionUnusable` like `musibench evaluate`.

    `order` names binding folders in the order of the evaluation; the others
    follow in the order of the registry.
    """
    check = check_prediction(folder, workspace)
    level = check.selection.level

    loaded: list[LoadedBinding] = []
    incomplete: list[BindingRecord] = []
    for path in folder.binding_folders():
        store = BindingStore(path, level)
        record = store.read_record()
        if record is None:
            continue
        aggregates = store.read_aggregates()
        if not record.complete or aggregates is None:
            incomplete.append(record)
            continue
        entry = find(record.metric)
        loaded.append(
            LoadedBinding(
                folder_name=path.name,
                record=record,
                samples=store.read_samples(),
                aggregates=aggregates,
                store=store,
                metric=entry.load() if entry is not None else None,
            )
        )

    loaded.sort(key=lambda binding: binding_order(binding, order or []))
    bindings = [binding for binding in loaded if binding.is_comparison]
    failures = [binding for binding in loaded if binding.record.metric == "failures"]
    time = next((binding for binding in loaded if binding.record.metric == "time"), None)
    header = next(
        (binding for binding in loaded if binding.record.metric == HEADER_NORMALIZATION), None
    )
    output_files = list(check.manifest.output_files)
    failures.sort(
        key=lambda binding: (
            output_files.index(binding.record.predicted_file)
            if binding.record.predicted_file in output_files
            else len(output_files)
        )
    )

    executions: dict[SampleId, Execution | None] = {}
    for sample in check.selection.samples:
        try:
            executions[sample.id] = folder.read_execution(sample.id)
        except InvalidExecution:
            executions[sample.id] = None

    return ReportData(
        folder=folder,
        workspace=workspace,
        check=check,
        bindings=bindings,
        columns=columns_of(bindings),
        failures=failures,
        time=time,
        header=header,
        incomplete=incomplete,
        executions=executions,
        built_at=datetime.now(UTC),
    )


def binding_order(binding: LoadedBinding, order: list[str]) -> tuple[int, int, str]:
    """The evaluation's order first, then the registry's, then the folder name."""
    names = [entry.name for entry in REGISTRY]
    evaluation = order.index(binding.folder_name) if binding.folder_name in order else len(order)
    registry = names.index(binding.record.metric) if binding.record.metric in names else len(names)
    return evaluation, registry, binding.folder_name


def columns_of(bindings: list[LoadedBinding]) -> list[Column]:
    """One column per value: comparison values first, then introspection values."""
    bound = [binding.record.metric for binding in bindings]
    columns = []
    for binding in bindings:
        for spec in binding.record.values:
            label = spec.short_name
            if bound.count(binding.record.metric) > 1 and binding.record.gold_file is not None:
                label += f"[{binding.record.gold_file.rpartition('.')[2]}]"
            columns.append(Column(binding, spec, label))
    return sorted(columns, key=lambda column: column.introspection)
