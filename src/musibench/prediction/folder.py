"""A prediction folder on disk: its manifest, `pages/` and `metrics/`.

The layout is specified in docs/prediction-folder-structure.md. This module
only knows where things are. What should be there is decided from gold by
`samples.select_samples`, never from the contents of `pages/`.

`pages/` may hold intermediate outputs at other subdivision levels than the
prediction's (a page-level pipeline's staff crops), so everything here looks
only at the prediction's own level.
"""

import json
import math
from dataclasses import dataclass
from datetime import UTC
from functools import cached_property
from pathlib import Path
from typing import Any

from ..samples import SampleId, SubdivisionLevel
from .manifest import EXECUTION_FILE_NAME, MANIFEST_FILE_NAME, PredictionManifest


class InvalidExecution(ValueError):
    """An `execution.json` that does not follow the specification."""


@dataclass(frozen=True)
class Execution:
    """A sample's `execution.json`, see docs/prediction-folder-structure.md#executionjson."""

    seconds: float | None
    """Wall-clock time of the sample, `None` if unknown (which is not `0`)."""

    error: str | None
    """What went wrong, for humans; never used for scoring."""

    @staticmethod
    def from_json(data: Any) -> "Execution":
        if not isinstance(data, dict):
            raise InvalidExecution("must be a JSON object")
        seconds = data.get("seconds")
        if seconds is not None and (
            not isinstance(seconds, int | float)
            or isinstance(seconds, bool)
            or not math.isfinite(seconds)
            or seconds < 0
        ):
            raise InvalidExecution(
                f"seconds must be a non-negative number or null, not {seconds!r}"
            )
        error = data.get("error")
        if error is not None and not isinstance(error, str):
            raise InvalidExecution(f"error must be a string or null, not {error!r}")
        return Execution(seconds=None if seconds is None else float(seconds), error=error)

    def to_json(self) -> dict[str, Any]:
        return {"seconds": self.seconds, "error": self.error}

    @staticmethod
    def load(path: Path) -> "Execution":
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as error:
            raise InvalidExecution(f"is not valid JSON: {error}") from error
        return Execution.from_json(data)

    def save(self, path: Path) -> None:
        path.write_text(json.dumps(self.to_json(), indent=4) + "\n", encoding="utf-8")


class PredictionFolder:
    """One folder in `predictions/`."""

    def __init__(self, path: Path) -> None:
        self.path = Path(path)

    def __repr__(self) -> str:
        return f"PredictionFolder({str(self.path)!r})"

    @staticmethod
    def folder_name(manifest: PredictionManifest) -> str:
        """`{model name}__{dataset}__{level}__{timestamp}`, only for humans to read."""
        timestamp = manifest.created_at.astimezone(UTC).strftime("%Y-%m-%d-%H%M%S")
        return (
            f"{manifest.model_name}__{manifest.dataset_name}__"
            f"{manifest.subdivision_level}__{timestamp}"
        )

    @staticmethod
    def create(predictions: Path, manifest: PredictionManifest) -> "PredictionFolder":
        """Creates a new prediction folder in `predictions/` and writes its manifest.

        Raises `FileExistsError` if the folder exists, which takes two
        predictions of the same model started within the same second.
        """
        path = predictions / PredictionFolder.folder_name(manifest)
        predictions.mkdir(parents=True, exist_ok=True)
        path.mkdir()
        folder = PredictionFolder(path)
        manifest.save(folder.manifest_path)
        return folder

    @property
    def manifest_path(self) -> Path:
        return self.path / MANIFEST_FILE_NAME

    @property
    def pages_path(self) -> Path:
        return self.path / "pages"

    @property
    def metrics_path(self) -> Path:
        return self.path / "metrics"

    @property
    def reports_path(self) -> Path:
        return self.path / "reports"

    @cached_property
    def manifest(self) -> PredictionManifest:
        """The manifest, read once. Raises `InvalidManifest` or `FileNotFoundError`."""
        return PredictionManifest.load(self.manifest_path)

    @property
    def level(self) -> SubdivisionLevel:
        return self.manifest.subdivision_level

    # === samples ===

    def sample_folder(self, sample: SampleId) -> Path:
        """`pages/{page}` or `pages/{page}/{level}/{subdivision}`."""
        return self.pages_path / sample.relative_path(self.level)

    def predicted_file(self, sample: SampleId, file_name: str) -> Path:
        """Where a sample's output file is, whether or not it exists."""
        return self.sample_folder(sample) / file_name

    def existing_outputs(self, sample: SampleId) -> list[str]:
        """Which of the manifest's output files the sample has, in the manifest's order."""
        folder = self.sample_folder(sample)
        return [name for name in self.manifest.output_files if (folder / name).is_file()]

    def undeclared_files(self, sample: SampleId) -> list[str]:
        """Files in the sample folder that are neither outputs nor `execution.json`, sorted.

        Subfolders are not looked into: they hold intermediate outputs at other
        levels. Undeclared files are usually a naming mistake, such as an
        adapter that forgot to rename `image.musicxml` to `transcription.musicxml`.
        """
        folder = self.sample_folder(sample)
        if not folder.is_dir():
            return []
        expected = {*self.manifest.output_files, EXECUTION_FILE_NAME}
        return sorted(
            path.name for path in folder.iterdir() if path.is_file() and path.name not in expected
        )

    def sample_folders_on_disk(self) -> list[SampleId]:
        """The samples at the prediction's level that have a folder in `pages/`, sorted.

        This is what the folder holds, not what it should hold: use it only to
        find folders that are not samples of the prediction.
        """
        if not self.pages_path.is_dir():
            return []
        found: list[SampleId] = []
        for page in self.pages_path.iterdir():
            if not page.is_dir():
                continue
            if self.level is SubdivisionLevel.PAGE:
                found.append(SampleId(page.name, None))
                continue
            level_folder = page / self.level.value
            if level_folder.is_dir():
                found.extend(
                    SampleId(page.name, subdivision.name)
                    for subdivision in level_folder.iterdir()
                    if subdivision.is_dir()
                )
        return sorted(found)

    def page_folders_on_disk(self) -> list[str]:
        """Names of the folders directly in `pages/`, sorted."""
        if not self.pages_path.is_dir():
            return []
        return sorted(path.name for path in self.pages_path.iterdir() if path.is_dir())

    # === execution.json ===

    def execution_path(self, sample: SampleId) -> Path:
        return self.sample_folder(sample) / EXECUTION_FILE_NAME

    def read_execution(self, sample: SampleId) -> Execution | None:
        """The sample's `execution.json`, `None` if it has none, or `InvalidExecution`."""
        path = self.execution_path(sample)
        if not path.is_file():
            return None
        return Execution.load(path)

    def write_execution(self, sample: SampleId, execution: Execution) -> None:
        path = self.execution_path(sample)
        path.parent.mkdir(parents=True, exist_ok=True)
        execution.save(path)

    # === metrics/ ===

    def binding_folders(self) -> list[Path]:
        """The folders in `metrics/`, sorted by name, whether complete or not."""
        if not self.metrics_path.is_dir():
            return []
        return sorted(
            (path for path in self.metrics_path.iterdir() if path.is_dir()),
            key=lambda path: path.name,
        )
