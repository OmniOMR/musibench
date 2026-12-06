"""`prediction.json`: the manifest of a prediction.

The manifest is the contract between whoever produced a prediction and the
evaluation, and it is often written by hand (`external` predictions). So it is
validated as raw JSON first, collecting every problem with the field it
concerns, and only a manifest without problems becomes a `PredictionManifest`.
The fields are specified in docs/prediction-folder-structure.md#predictionjson.

Fields Musibench does not know are ignored, so that users can describe their
predictions further. Known fields of another runner are not: the specification
asks for them to be left out, and they are usually a sign of a manifest copied
from a prediction made in another way.
"""

import json
import re
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, ClassVar

from ..samples import SPLITS_FILE, SubdivisionLevel

MANIFEST_FILE_NAME = "prediction.json"

EXECUTION_FILE_NAME = "execution.json"
"""Reserved in every sample folder, so it cannot be an input or an output."""

PATH_SAFE = re.compile(r"^[A-Za-z0-9_.\-]+$")
"""Letters, digits, `-`, `_` and `.`: what a model name may contain."""

DATASET_VERSION = re.compile(r"^(?P<major>\d+)\.(?P<minor>\d+)$")
"""`{major}.{minor}`, as Musicorpus specifies `dataset_version`."""


# === the manifest ===


@dataclass(frozen=True)
class CliRunner:
    """A local model, see docs/performing-prediction-with-local-models.md."""

    NAME: ClassVar[str] = "cli"
    FIELDS: ClassVar[tuple[str, ...]] = ("command", "batch_size", "timeout")

    command: tuple[str, ...]
    batch_size: int
    timeout: float | None


@dataclass(frozen=True)
class MusibotRunner:
    """A Musibot pipeline, see docs/performing-prediction-with-musibot.md."""

    NAME: ClassVar[str] = "musibot"
    FIELDS: ClassVar[tuple[str, ...]] = ("pipeline", "musibot_url", "concurrency")

    pipeline_name: str
    pipeline_version: str
    musibot_url: str
    concurrency: int


@dataclass(frozen=True)
class ExternalRunner:
    """A prediction made outside Musibench, with the manifest written by hand."""

    NAME: ClassVar[str] = "external"
    FIELDS: ClassVar[tuple[str, ...]] = ()


Runner = CliRunner | MusibotRunner | ExternalRunner

RUNNERS: tuple[type[CliRunner] | type[MusibotRunner] | type[ExternalRunner], ...] = (
    CliRunner,
    MusibotRunner,
    ExternalRunner,
)


@dataclass(frozen=True)
class PredictionManifest:
    """The fields of `prediction.json`."""

    musibench_version: str
    model_name: str
    runner: Runner
    dataset_name: str
    dataset_version: str
    splits_file: str
    split: str
    subdivision_level: SubdivisionLevel
    input_files: tuple[str, ...]
    output_files: tuple[str, ...]
    created_at: datetime
    """Timezone-aware, in UTC."""

    @property
    def dataset_major_version(self) -> int:
        return dataset_version_parts(self.dataset_version)[0]

    @staticmethod
    def validate(data: Any) -> list["ManifestProblem"]:
        """Every problem of a parsed `prediction.json`, in the order of its fields."""
        return _Validator().validate(data)

    @staticmethod
    def from_json(data: Any) -> "PredictionManifest":
        """Builds the manifest from parsed JSON, or raises `InvalidManifest`."""
        problems = PredictionManifest.validate(data)
        if problems:
            raise InvalidManifest(problems)

        model = data["model"]
        runner: Runner
        if model["runner"] == CliRunner.NAME:
            timeout = model["timeout"]
            runner = CliRunner(
                command=tuple(model["command"]),
                batch_size=model["batch_size"],
                timeout=None if timeout is None else float(timeout),
            )
        elif model["runner"] == MusibotRunner.NAME:
            runner = MusibotRunner(
                pipeline_name=model["pipeline"]["name"],
                pipeline_version=model["pipeline"]["version"],
                musibot_url=model["musibot_url"],
                concurrency=model["concurrency"],
            )
        else:
            runner = ExternalRunner()

        return PredictionManifest(
            musibench_version=data["musibench_version"],
            model_name=model["name"],
            runner=runner,
            dataset_name=data["dataset"]["name"],
            dataset_version=data["dataset"]["version"],
            splits_file=data["split"]["splits_file"],
            split=data["split"]["name"],
            subdivision_level=SubdivisionLevel(data["subdivision_level"]),
            input_files=tuple(data["input_files"]),
            output_files=tuple(data["output_files"]),
            created_at=parse_timestamp(data["created_at"]),
        )

    def to_json(self) -> dict[str, Any]:
        """The manifest as JSON, with the fields in the order of the specification."""
        model: dict[str, Any] = {"name": self.model_name, "runner": self.runner.NAME}
        match self.runner:
            case CliRunner():
                model["command"] = list(self.runner.command)
                model["batch_size"] = self.runner.batch_size
                model["timeout"] = self.runner.timeout
            case MusibotRunner():
                model["pipeline"] = {
                    "name": self.runner.pipeline_name,
                    "version": self.runner.pipeline_version,
                }
                model["musibot_url"] = self.runner.musibot_url
                model["concurrency"] = self.runner.concurrency
            case ExternalRunner():
                pass

        return {
            "musibench_version": self.musibench_version,
            "model": model,
            "dataset": {"name": self.dataset_name, "version": self.dataset_version},
            "split": {"splits_file": self.splits_file, "name": self.split},
            "subdivision_level": self.subdivision_level.value,
            "input_files": list(self.input_files),
            "output_files": list(self.output_files),
            "created_at": format_timestamp(self.created_at),
        }

    @staticmethod
    def load(path: Path) -> "PredictionManifest":
        """Reads a `prediction.json`, or raises `InvalidManifest` with every problem.

        A missing file raises `FileNotFoundError`, which is not a problem of
        the manifest but of the folder.
        """
        text = path.read_text(encoding="utf-8")
        try:
            data = json.loads(text)
        except json.JSONDecodeError as error:
            raise InvalidManifest([ManifestProblem(None, f"is not valid JSON: {error}")]) from error
        return PredictionManifest.from_json(data)

    def save(self, path: Path) -> None:
        """Writes the manifest, indented like the examples in the documentation."""
        path.write_text(json.dumps(self.to_json(), indent=4) + "\n", encoding="utf-8")


# === problems ===


@dataclass(frozen=True)
class ManifestProblem:
    """One thing wrong with a manifest, and the field it concerns."""

    field: str | None
    """Dotted, as in the specification (`model.runner`), or `None` for the whole file."""

    message: str

    def __str__(self) -> str:
        return self.message if self.field is None else f"{self.field}: {self.message}"


class InvalidManifest(Exception):
    """A manifest with problems. All of them are listed, not only the first."""

    def __init__(self, problems: list[ManifestProblem]) -> None:
        super().__init__("; ".join(str(problem) for problem in problems))
        self.problems = problems


# === timestamps and versions ===


def parse_timestamp(value: str) -> datetime:
    """Parses an ISO 8601 timestamp in UTC, such as `2026-12-04T13:58:51Z`.

    Raises `ValueError` for anything else, including a timestamp without a
    timezone or in another one.
    """
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        raise ValueError("is not an ISO 8601 timestamp") from None
    if parsed.utcoffset() is None:
        raise ValueError("has no timezone: write it in UTC, ending with Z")
    if parsed.utcoffset() != UTC.utcoffset(None):
        raise ValueError("is not in UTC: write it in UTC, ending with Z")
    return parsed.astimezone(UTC)


def format_timestamp(value: datetime) -> str:
    """`2026-12-04T13:58:51Z`, the form the specification uses."""
    return value.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def dataset_version_parts(version: str) -> tuple[int, int]:
    """`(major, minor)` of a `{major}.{minor}` dataset version, or `ValueError`."""
    match = DATASET_VERSION.match(version)
    if match is None:
        raise ValueError(f"{version!r} is not a {{major}}.{{minor}} dataset version")
    return int(match.group("major")), int(match.group("minor"))


# === validation ===


class _Validator:
    """Walks a parsed manifest and collects its problems.

    Each check reports and moves on, so that one missing object does not hide
    the problems of its siblings. Fields inside a missing or mistyped object
    are not reported on their own: the object's problem says it all.
    """

    def __init__(self) -> None:
        self.problems: list[ManifestProblem] = []

    def report(self, field: str | None, message: str) -> None:
        self.problems.append(ManifestProblem(field, message))

    def validate(self, data: Any) -> list[ManifestProblem]:
        if not isinstance(data, dict):
            self.report(None, f"must be a JSON object, not {json_type(data)}")
            return self.problems

        self.non_empty_string(data, "musibench_version", "musibench_version")
        self.model(data)

        dataset = self.object(data, "dataset", "dataset")
        if dataset is not None:
            self.non_empty_string(dataset, "name", "dataset.name")
            version = self.non_empty_string(dataset, "version", "dataset.version")
            if version is not None and DATASET_VERSION.match(version) is None:
                self.report(
                    "dataset.version",
                    f"must be {{major}}.{{minor}}, as in the dataset's musicorpus.json, "
                    f"not {version!r}",
                )

        split = self.object(data, "split", "split")
        if split is not None:
            splits_file = self.non_empty_string(split, "splits_file", "split.splits_file")
            if splits_file is not None and SPLITS_FILE.match(splits_file) is None:
                self.report(
                    "split.splits_file",
                    f"must be splits.json or splits.{{variant}}.json, not {splits_file!r}",
                )
            self.non_empty_string(split, "name", "split.name")

        level = self.non_empty_string(data, "subdivision_level", "subdivision_level")
        if level is not None and level not in SubdivisionLevel:
            self.report(
                "subdivision_level",
                f"must be one of {', '.join(SubdivisionLevel)}, not {level!r}",
            )

        inputs = self.file_names(data, "input_files")
        outputs = self.file_names(data, "output_files")
        if inputs is not None and outputs is not None:
            for name in outputs:
                if name in inputs:
                    self.report(
                        "output_files",
                        f"{name!r} is also an input file: "
                        "inputs are not copied into a prediction, so it cannot be an output",
                    )

        created_at = self.non_empty_string(data, "created_at", "created_at")
        if created_at is not None:
            try:
                parse_timestamp(created_at)
            except ValueError as error:
                self.report("created_at", f"{error} (e.g. 2026-12-04T13:58:51Z): {created_at!r}")

        return self.problems

    def model(self, data: dict[str, Any]) -> None:
        model = self.object(data, "model", "model")
        if model is None:
            return

        name = self.non_empty_string(model, "name", "model.name")
        if name is not None and PATH_SAFE.match(name) is None:
            self.report(
                "model.name",
                f"must be path-safe (letters, digits, -, _ and .), not {name!r}",
            )

        runner_name = self.non_empty_string(model, "runner", "model.runner")
        if runner_name is None:
            return
        runners = {runner.NAME: runner for runner in RUNNERS}
        runner = runners.get(runner_name)
        if runner is None:
            self.report(
                "model.runner",
                f"must be one of {', '.join(runners)}, not {runner_name!r}",
            )
            return

        for other in RUNNERS:
            if other is runner:
                continue
            for field in other.FIELDS:
                if field in model:
                    self.report(
                        f"model.{field}",
                        f"applies only to the {other.NAME} runner: "
                        f"leave it out for the {runner.NAME} runner",
                    )

        if runner is CliRunner:
            command = self.required(model, "command", "model.command")
            if command is not None and (
                not isinstance(command, list)
                or not command
                or not all(isinstance(part, str) for part in command)
            ):
                self.report("model.command", "must be a non-empty list of strings")
            self.positive_integer(model, "batch_size", "model.batch_size")
            if "timeout" not in model:
                self.report("model.timeout", "is required: a number of seconds, or null")
            elif model["timeout"] is not None and not (
                is_number(model["timeout"]) and model["timeout"] > 0
            ):
                self.report("model.timeout", "must be a positive number of seconds, or null")

        elif runner is MusibotRunner:
            pipeline = self.object(model, "pipeline", "model.pipeline")
            if pipeline is not None:
                self.non_empty_string(pipeline, "name", "model.pipeline.name")
                self.non_empty_string(pipeline, "version", "model.pipeline.version")
            self.non_empty_string(model, "musibot_url", "model.musibot_url")
            self.positive_integer(model, "concurrency", "model.concurrency")

    def file_names(self, data: dict[str, Any], key: str) -> list[str] | None:
        """A non-empty list of distinct plain file names, or `None` if it is not one."""
        value = self.required(data, key, key)
        if value is None:
            return None
        if not isinstance(value, list) or not value:
            self.report(key, "must be a non-empty list of file names")
            return None

        names: list[str] = []
        for name in value:
            if not isinstance(name, str) or not name:
                self.report(key, f"must hold only non-empty strings, not {json.dumps(name)}")
            elif "/" in name or "\\" in name or name in (".", ".."):
                self.report(
                    key,
                    f"{name!r} is not a file name: files are named relative to the sample folder, "
                    "without any folder",
                )
            elif name == EXECUTION_FILE_NAME:
                self.report(key, f"{name!r} is reserved for the execution information of a sample")
            elif name in names:
                self.report(key, f"{name!r} is listed twice")
            else:
                names.append(name)
        return names

    # --- primitives ---

    def required(self, data: dict[str, Any], key: str, field: str) -> Any:
        """The value, or `None` after reporting it missing or `null`."""
        if key not in data:
            self.report(field, "is required")
            return None
        if data[key] is None:
            self.report(field, "must not be null")
            return None
        return data[key]

    def object(self, data: dict[str, Any], key: str, field: str) -> dict[str, Any] | None:
        value = self.required(data, key, field)
        if value is None:
            return None
        if not isinstance(value, dict):
            self.report(field, f"must be an object, not {json_type(value)}")
            return None
        return value

    def non_empty_string(self, data: dict[str, Any], key: str, field: str) -> str | None:
        value = self.required(data, key, field)
        if value is None:
            return None
        if not isinstance(value, str):
            self.report(field, f"must be a string, not {json_type(value)}")
            return None
        if not value.strip():
            self.report(field, "must not be empty")
            return None
        return value

    def positive_integer(self, data: dict[str, Any], key: str, field: str) -> None:
        value = self.required(data, key, field)
        if value is None:
            return
        if not isinstance(value, int) or isinstance(value, bool) or value < 1:
            self.report(field, f"must be a positive integer, not {json.dumps(value)}")


def is_number(value: Any) -> bool:
    """A JSON number: `bool` is an `int` in python, but not a number in JSON."""
    return isinstance(value, int | float) and not isinstance(value, bool)


def json_type(value: Any) -> str:
    """What a parsed JSON value is, named as JSON names it."""
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "a boolean"
    if isinstance(value, int | float):
        return "a number"
    if isinstance(value, str):
        return "a string"
    if isinstance(value, list):
        return "a list"
    return "an object"
