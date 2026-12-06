"""Checking a prediction folder against its manifest and the gold dataset.

This is `musibench check`, and the first thing `musibench evaluate` does. It
computes no metric. It establishes that the folder can be evaluated at all
(the manifest is valid, the dataset is there in the manifest's major version,
the split exists) and then summarizes, for each selected sample, which output
files exist.

A missing output is not a problem of the folder: it is a failure of the
model, which evaluation counts as a 100% error. What is reported besides are
things that are probably mistakes but cannot be told apart from intended data
(see docs/architecture.md#musibench-check): folders in `pages/` that are not
samples of the prediction (often a wrong path or split), and files next to the
outputs that the manifest does not declare (often a wrong file name).
"""

from collections import Counter
from dataclasses import dataclass, field

from musicorpus import Dataset

from ..samples import SampleId, SampleSelection, SelectionError, select_samples
from ..workspace import DatasetNotFound, Workspace
from .folder import InvalidExecution, PredictionFolder
from .manifest import (
    MANIFEST_FILE_NAME,
    InvalidManifest,
    PredictionManifest,
    dataset_version_parts,
)

EXAMPLES = 5
"""How many examples a warning names before it says how many more there are."""


class PredictionUnusable(Exception):
    """The folder cannot be evaluated. Every problem found is listed."""

    def __init__(self, problems: list[str]) -> None:
        super().__init__("; ".join(problems))
        self.problems = problems


@dataclass
class CheckReport:
    """What a usable prediction folder holds, compared with what it should."""

    folder: PredictionFolder
    manifest: PredictionManifest
    dataset: Dataset
    selection: SampleSelection
    outputs: dict[SampleId, list[str]]
    """The output files each selected sample has, in the manifest's order."""

    warnings: list[str] = field(default_factory=list)

    @property
    def complete(self) -> int:
        """Samples with every output file."""
        expected = len(self.manifest.output_files)
        return sum(1 for present in self.outputs.values() if len(present) == expected)

    def incomplete(self) -> list[SampleId]:
        """The samples missing at least one output file, sorted."""
        expected = len(self.manifest.output_files)
        return sorted(sample for sample, present in self.outputs.items() if len(present) < expected)

    def missing(self) -> dict[str, int]:
        """For each output file, in the manifest's order, how many samples miss it."""
        present = Counter(name for names in self.outputs.values() for name in names)
        total = len(self.outputs)
        return {name: total - present[name] for name in self.manifest.output_files}

    def summary_lines(self) -> list[str]:
        """The counts of complete samples and of missing outputs, as `predict` prints them too."""
        missing = {name: count for name, count in self.missing().items() if count > 0}
        width = len(str(max([self.complete, *missing.values()])))
        lines = [f"  {self.complete:>{width}} complete"]
        lines.extend(f"  {count:>{width}} missing {name}" for name, count in missing.items())
        return lines

    def describe(self) -> str:
        """`UFAL.OmniOMR 1.0 (test split, Staves level, 260 samples)`."""
        samples = plural(len(self.selection.samples), "sample")
        return (
            f"{self.manifest.dataset_name} {self.manifest.dataset_version} "
            f"({describe_split(self.manifest)}, {samples})"
        )

    def warning_lines(self) -> list[str]:
        """The warnings, under a heading and after an empty line, or nothing."""
        if not self.warnings:
            return []
        return ["", "Warnings:", *(f"  - {warning}" for warning in self.warnings)]


def describe_split(manifest: PredictionManifest) -> str:
    """`test split, Staves level`, naming the splits file unless it is the default."""
    split = f"{manifest.split} split"
    if manifest.splits_file != "splits.json":
        split += f" of {manifest.splits_file}"
    return f"{split}, {manifest.subdivision_level} level"


def check_prediction(folder: PredictionFolder, workspace: Workspace) -> CheckReport:
    """Checks a prediction folder, or raises `PredictionUnusable`."""
    if not folder.path.is_dir():
        raise PredictionUnusable([f"There is no folder {folder.path}."])
    if not folder.manifest_path.is_file():
        raise PredictionUnusable(
            [
                f"{folder.path} is not a prediction folder: it has no {MANIFEST_FILE_NAME}. "
                "See docs/prediction-folder-structure.md for how to write one."
            ]
        )

    try:
        manifest = folder.manifest
    except InvalidManifest as error:
        raise PredictionUnusable(
            [f"{MANIFEST_FILE_NAME}: {problem}" for problem in error.problems]
        ) from error

    warnings: list[str] = []
    dataset = open_dataset(manifest, workspace, warnings)

    try:
        selection = select_samples(
            dataset,
            manifest.splits_file,
            manifest.split,
            manifest.subdivision_level,
            list(manifest.input_files),
        )
    except SelectionError as error:
        raise PredictionUnusable([str(error)]) from error

    outputs = {sample.id: folder.existing_outputs(sample.id) for sample in selection.samples}
    report = CheckReport(folder, manifest, dataset, selection, outputs, warnings)

    warn_about_selection(report)
    warn_about_pages_folder(report)
    return report


def open_dataset(
    manifest: PredictionManifest, workspace: Workspace, warnings: list[str]
) -> Dataset:
    """The dataset of the manifest, if it is there in the same major version."""
    try:
        dataset = workspace.dataset(manifest.dataset_name)
    except DatasetNotFound as error:
        raise PredictionUnusable([str(error)]) from error

    try:
        version = dataset.manifest.dataset_version
        major, minor = dataset_version_parts(version)
    except (OSError, KeyError, ValueError) as error:
        raise PredictionUnusable(
            [f"Cannot read the dataset_version of {dataset.name} from its musicorpus.json: {error}"]
        ) from error

    expected_major, expected_minor = dataset_version_parts(manifest.dataset_version)
    if major != expected_major:
        raise PredictionUnusable(
            [
                f"The prediction was made on {dataset.name} {manifest.dataset_version}, "
                f"but datasets/ holds version {version}. A different major version may have "
                "different samples, so it cannot be evaluated: use the dataset version the "
                "prediction was made with, or predict again."
            ]
        )
    if minor != expected_minor:
        warnings.append(
            f"The prediction was made on {dataset.name} {manifest.dataset_version}, but "
            f"datasets/ holds version {version}. The samples are the same, but the gold "
            "annotations may differ."
        )
    return dataset


def warn_about_selection(report: CheckReport) -> None:
    """What the split names but cannot be predicted."""
    selection = report.selection
    manifest = report.manifest

    if selection.missing_pages:
        count = len(selection.missing_pages)
        report.warnings.append(
            f"The split names {plural(count, 'page')} that {agree(count, 'is', 'are')} "
            "not in the dataset: " + examples(selection.missing_pages)
        )
    if selection.without_inputs:
        count = len(selection.without_inputs)
        report.warnings.append(
            f"{plural(count, 'sample')} at the {manifest.subdivision_level} level "
            f"{agree(count, 'lacks', 'lack')} an input file ({', '.join(manifest.input_files)}), "
            f"so {agree(count, 'it is', 'they are')} not part of the prediction: "
            + examples([str(sample) for sample in selection.without_inputs])
        )
    if not selection.samples:
        report.warnings.append(
            f"The {manifest.split} split of {manifest.dataset_name} has no samples at the "
            f"{manifest.subdivision_level} level with the input files "
            f"({', '.join(manifest.input_files)}), so there is nothing to evaluate."
        )


def warn_about_pages_folder(report: CheckReport) -> None:
    """What is in `pages/` but is probably not meant to be there."""
    folder = report.folder
    selected = set(report.outputs)
    pages = set(report.selection.pages)

    unknown_pages = [page for page in folder.page_folders_on_disk() if page not in pages]
    if unknown_pages:
        count = len(unknown_pages)
        report.warnings.append(
            f"{plural(count, 'folder')} in pages/ {agree(count, 'is', 'are')} not a page of "
            f"the {report.manifest.split} split, so evaluation ignores "
            f"{agree(count, 'it', 'them')}: " + examples(unknown_pages)
        )

    unknown_samples = [
        sample
        for sample in folder.sample_folders_on_disk()
        if sample not in selected and sample.page in pages
    ]
    if unknown_samples:
        count = len(unknown_samples)
        level = report.manifest.subdivision_level
        report.warnings.append(
            f"{plural(count, 'folder')} at the {level} level in pages/ "
            f"{agree(count, 'is', 'are')} not a sample of the prediction, "
            f"so evaluation ignores {agree(count, 'it', 'them')}: "
            + examples([f"pages/{sample.relative_path(level)}" for sample in unknown_samples])
        )

    undeclared: Counter[str] = Counter()
    invalid_executions: list[str] = []
    for sample in report.outputs:
        undeclared.update(folder.undeclared_files(sample))
        try:
            folder.read_execution(sample)
        except InvalidExecution as error:
            invalid_executions.append(f"{sample} ({error})")

    if undeclared:
        named = [f"{name} ({plural(count, 'sample')})" for name, count in undeclared.most_common()]
        report.warnings.append(
            "Sample folders hold files that are not among the output files of "
            f"{MANIFEST_FILE_NAME} (a wrong file name?): " + examples(named)
        )
    if invalid_executions:
        report.warnings.append(
            f"{plural(len(invalid_executions), 'execution.json file')} cannot be read, "
            "so evaluation will not know the time of the sample: " + examples(invalid_executions)
        )


def plural(count: int, noun: str) -> str:
    """`1 sample`, `3 samples`."""
    return f"{count} {noun}" if count == 1 else f"{count} {noun}s"


def agree(count: int, singular: str, plural: str) -> str:
    """The word that agrees with `count`: `is` or `are`."""
    return singular if count == 1 else plural


def examples(items: list[str]) -> str:
    """The first few items, and how many more there are."""
    shown = ", ".join(items[:EXAMPLES])
    rest = len(items) - EXAMPLES
    return shown if rest <= 0 else f"{shown} and {rest} more"
