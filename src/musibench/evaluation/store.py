"""One binding folder in `metrics/`: its files, read and written.

The format is specified in docs/prediction-folder-structure.md#metrics.
Whole files are written to a temporary name and renamed, so a reader never sees
half of one. `samples.jsonl` is the exception while a binding is computed: its
lines are appended as samples finish, so an interrupted evaluation keeps them.
Reading tolerates a last line cut short, and a later line for a sample
replaces an earlier one.
"""

import json
import os
import shutil
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

from ..metrics.base import Diagnostics, State, ValueSpec
from ..samples import SampleId, SubdivisionLevel

BINDING_FILE = "binding.json"
SAMPLES_FILE = "samples.jsonl"
AGGREGATES_FILE = "aggregates.json"
DIAGNOSTICS_FOLDER = "diagnostics"
DIAGNOSTICS_FILE = "diagnostics.json"

Status = Literal["ok", "failed", "skipped"]

EXTRA_FIELDS = ("changes",)
"""The fields of `samples.jsonl` lines that only some bindings have."""


@dataclass(frozen=True)
class SampleResult:
    """One line of `samples.jsonl`."""

    sample: SampleId
    status: Status
    reason: str | None
    """`missing file` or `cannot parse` if `failed`, `no gold` or `gold not usable` if `skipped`."""

    error: str | dict[str, str] | None
    """A message, or for *failures* the messages by source (`execution`, metric names)."""

    state: State | None
    values: dict[str, float | None]
    size: float | None
    diagnostics: str | None
    """Path of the diagnostics file, relative to the binding folder."""

    gold_sha256: str | None
    predicted_sha256: str | None

    extra: dict[str, Any] | None = field(default=None)
    """Fields only some bindings have: `changes` for *header-normalization*."""

    def to_json(self) -> dict[str, Any]:
        data = {
            "page": self.sample.page,
            "subdivision": self.sample.subdivision,
            "status": self.status,
            "reason": self.reason,
            "error": self.error,
            "state": self.state,
            "values": self.values,
            "size": self.size,
            "diagnostics": self.diagnostics,
            "gold_sha256": self.gold_sha256,
            "predicted_sha256": self.predicted_sha256,
        }
        data.update(self.extra or {})
        return data

    @staticmethod
    def from_json(data: dict[str, Any]) -> "SampleResult":
        extra = {name: data[name] for name in EXTRA_FIELDS if name in data}
        return SampleResult(
            sample=SampleId(data["page"], data["subdivision"]),
            status=data["status"],
            reason=data["reason"],
            error=data["error"],
            state=data["state"],
            values=data["values"],
            size=data["size"],
            diagnostics=data["diagnostics"],
            gold_sha256=data["gold_sha256"],
            predicted_sha256=data["predicted_sha256"],
            extra=extra or None,
        )


@dataclass(frozen=True)
class BindingRecord:
    """`binding.json`: what was computed, with which version, and whether it is complete."""

    metric: str
    metric_version: str
    kind: str
    gold_file: str | None
    predicted_file: str
    description: str
    size_description: str
    values: tuple[ValueSpec, ...]
    dependencies: dict[str, str | None]
    musibench_version: str
    evaluated_at: str
    complete: bool
    header_normalization_version: str | None = None
    """For a binding comparing MusicXML with MusicXML (docs/invisible-header-normalization.md)."""

    def to_json(self) -> dict[str, Any]:
        return {
            "metric": self.metric,
            "metric_version": self.metric_version,
            "kind": self.kind,
            "gold_file": self.gold_file,
            "predicted_file": self.predicted_file,
            "description": self.description,
            "size_description": self.size_description,
            "values": [
                {
                    "name": value.name,
                    "short_name": value.short_name,
                    "unit": value.unit,
                    "better": value.better,
                }
                for value in self.values
            ],
            "dependencies": self.dependencies,
            "header_normalization_version": self.header_normalization_version,
            "musibench_version": self.musibench_version,
            "evaluated_at": self.evaluated_at,
            "complete": self.complete,
        }

    @staticmethod
    def from_json(data: dict[str, Any]) -> "BindingRecord":
        return BindingRecord(
            metric=data["metric"],
            metric_version=data["metric_version"],
            kind=data["kind"],
            gold_file=data["gold_file"],
            predicted_file=data["predicted_file"],
            description=data["description"],
            size_description=data["size_description"],
            values=tuple(
                ValueSpec(v["name"], v["short_name"], v["unit"], v["better"])
                for v in data["values"]
            ),
            dependencies=data["dependencies"],
            musibench_version=data["musibench_version"],
            evaluated_at=data["evaluated_at"],
            complete=data["complete"],
            header_normalization_version=data.get("header_normalization_version"),
        )


class BindingStore:
    """The files of one binding folder."""

    def __init__(self, path: Path, level: SubdivisionLevel) -> None:
        self.path = path
        self.level = level

    # === binding.json ===

    def read_record(self) -> BindingRecord | None:
        """`binding.json`, or `None` when it is missing or cannot be read."""
        try:
            data = json.loads((self.path / BINDING_FILE).read_text(encoding="utf-8"))
            return BindingRecord.from_json(data)
        except (OSError, ValueError, KeyError, TypeError):
            return None

    def write_record(self, record: BindingRecord) -> None:
        write_atomically(self.path / BINDING_FILE, dump(record.to_json()))

    # === samples.jsonl ===

    def read_samples(self) -> dict[SampleId, SampleResult]:
        """The lines of `samples.jsonl` by sample; unreadable lines are left out."""
        path = self.path / SAMPLES_FILE
        if not path.is_file():
            return {}
        results: dict[SampleId, SampleResult] = {}
        for line in path.read_text(encoding="utf-8").splitlines():
            try:
                result = SampleResult.from_json(json.loads(line))
            except (ValueError, KeyError, TypeError):
                continue  # a line cut short by an interrupted evaluation
            results[result.sample] = result
        return results

    def append_sample(self, result: SampleResult) -> None:
        self.path.mkdir(parents=True, exist_ok=True)
        with (self.path / SAMPLES_FILE).open("a", encoding="utf-8") as file:
            file.write(json.dumps(result.to_json(), ensure_ascii=False) + "\n")

    def write_samples(self, results: list[SampleResult]) -> None:
        """Rewrites `samples.jsonl` with these results, in sample order."""
        lines = [
            json.dumps(result.to_json(), ensure_ascii=False)
            for result in sorted(results, key=lambda result: result.sample)
        ]
        write_atomically(self.path / SAMPLES_FILE, "".join(line + "\n" for line in lines))

    # === aggregates.json ===

    def read_aggregates(self) -> dict[str, Any] | None:
        try:
            data: dict[str, Any] = json.loads(
                (self.path / AGGREGATES_FILE).read_text(encoding="utf-8")
            )
            return data
        except (OSError, ValueError):
            return None

    def write_aggregates(self, aggregates: dict[str, Any]) -> None:
        write_atomically(self.path / AGGREGATES_FILE, dump(aggregates))

    # === diagnostics/ ===

    def diagnostics_path(self, sample: SampleId) -> str:
        """Relative to the binding folder, as `samples.jsonl` records it."""
        relative = sample.relative_path(self.level)
        return f"{DIAGNOSTICS_FOLDER}/{relative}/{DIAGNOSTICS_FILE}"

    def write_diagnostics(self, sample: SampleId, diagnostics: Diagnostics | None) -> str | None:
        """Writes or removes a sample's diagnostics, returning the path to record."""
        relative = self.diagnostics_path(sample)
        path = self.path / relative
        if diagnostics is None:
            path.unlink(missing_ok=True)
            return None
        path.parent.mkdir(parents=True, exist_ok=True)
        write_atomically(path, dump(diagnostics))
        return relative

    def read_diagnostics(self, result: SampleResult) -> Diagnostics | None:
        if result.diagnostics is None:
            return None
        data: Diagnostics = json.loads((self.path / result.diagnostics).read_text("utf-8"))
        return data

    # === the folder ===

    def clear(self) -> None:
        """Removes the whole binding folder, to compute it from scratch."""
        if self.path.exists():
            shutil.rmtree(self.path)


def dump(data: Any) -> str:
    return json.dumps(data, indent=4, ensure_ascii=False) + "\n"


def write_atomically(path: Path, text: str) -> None:
    """Writes to a temporary name in the same folder and renames it over `path`."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(text, encoding="utf-8")
    os.replace(temporary, path)
