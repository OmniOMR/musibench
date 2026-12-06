"""Tests for reading, writing and validating `prediction.json`."""

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from conftest import EXTERNAL_MANIFEST, manifest_data

from musibench.prediction.manifest import (
    CliRunner,
    ExternalRunner,
    InvalidManifest,
    MusibotRunner,
    PredictionManifest,
)
from musibench.samples import SubdivisionLevel

CLI_MODEL = {
    "name": "zeus-ayce-2026-08-03",
    "runner": "cli",
    "command": ["adapters/zeus.sh"],
    "batch_size": 32,
    "timeout": None,
}

MUSIBOT_MODEL = {
    "name": "mzk-page-2",
    "runner": "musibot",
    "pipeline": {"name": "mzk-page", "version": "2"},
    "musibot_url": "https://quest.ms.mff.cuni.cz/musibot/",
    "concurrency": 4,
}


def problems(data: Any) -> list[str]:
    return [str(problem) for problem in PredictionManifest.validate(data)]


# === the examples of the documentation are valid ===


def test_the_external_example_is_valid() -> None:
    manifest = PredictionManifest.from_json(EXTERNAL_MANIFEST)

    assert manifest.model_name == "my-model-2026-11-30"
    assert manifest.runner == ExternalRunner()
    assert manifest.dataset_name == "Musibench.Fixture"
    assert manifest.dataset_major_version == 1
    assert manifest.splits_file == "splits.json"
    assert manifest.split == "test"
    assert manifest.subdivision_level is SubdivisionLevel.PAGE
    assert manifest.input_files == ("image.jpg",)
    assert manifest.output_files == ("transcription.musicxml",)
    assert manifest.created_at == datetime(2026, 11, 30, 8, 0, 0, tzinfo=UTC)


def test_the_cli_example_is_valid() -> None:
    manifest = PredictionManifest.from_json(manifest_data(model=CLI_MODEL))

    assert manifest.runner == CliRunner(command=("adapters/zeus.sh",), batch_size=32, timeout=None)


def test_the_musibot_example_is_valid() -> None:
    manifest = PredictionManifest.from_json(manifest_data(model=MUSIBOT_MODEL))

    assert manifest.runner == MusibotRunner(
        pipeline_name="mzk-page",
        pipeline_version="2",
        musibot_url="https://quest.ms.mff.cuni.cz/musibot/",
        concurrency=4,
    )


@pytest.mark.parametrize("model", [EXTERNAL_MANIFEST["model"], CLI_MODEL, MUSIBOT_MODEL])
def test_saving_writes_what_was_loaded(model: dict[str, Any], tmp_path: Path) -> None:
    data = manifest_data(model=model)
    path = tmp_path / "prediction.json"

    PredictionManifest.from_json(data).save(path)

    assert json.loads(path.read_text()) == data
    assert PredictionManifest.load(path) == PredictionManifest.from_json(data)


def test_unknown_fields_are_ignored() -> None:
    data = manifest_data(notes="my notes", model__checkpoint="last.ckpt")

    assert problems(data) == []


def test_a_cli_timeout_in_seconds() -> None:
    manifest = PredictionManifest.from_json(manifest_data(model={**CLI_MODEL, "timeout": 600}))

    assert isinstance(manifest.runner, CliRunner)
    assert manifest.runner.timeout == 600.0


# === problems ===


def test_every_problem_is_reported_at_once() -> None:
    data = manifest_data(
        musibench_version=None,
        model__runner="local",
        subdivision_level="Measures",
        created_at="yesterday",
    )

    assert problems(data) == [
        "musibench_version: is required",
        "model.runner: must be one of cli, musibot, external, not 'local'",
        "subdivision_level: must be one of Page, Staves, Grandstaves, Systems, not 'Measures'",
        "created_at: is not an ISO 8601 timestamp (e.g. 2026-12-04T13:58:51Z): 'yesterday'",
    ]


@pytest.mark.parametrize(
    ("changes", "expected"),
    [
        ({"model": None}, "model: is required"),
        ({"model": "zeus"}, "model: must be an object, not a string"),
        ({"model__name": "zeus/1"}, "model.name: must be path-safe"),
        ({"model__name": ""}, "model.name: must not be empty"),
        ({"dataset__version": "1"}, "dataset.version: must be {major}.{minor}"),
        ({"dataset__name": None}, "dataset.name: is required"),
        ({"split__splits_file": "test.json"}, "split.splits_file: must be splits.json"),
        ({"split__name": 3}, "split.name: must be a string, not a number"),
        ({"input_files": []}, "input_files: must be a non-empty list"),
        ({"output_files": "transcription.musicxml"}, "output_files: must be a non-empty list"),
        ({"output_files": ["Staves/transcription.musicxml"]}, "output_files: 'Staves/"),
        ({"output_files": ["a.lmx", "a.lmx"]}, "output_files: 'a.lmx' is listed twice"),
        ({"output_files": ["execution.json"]}, "output_files: 'execution.json' is reserved"),
        ({"output_files": ["image.jpg"]}, "output_files: 'image.jpg' is also an input file"),
        ({"created_at": "2026-11-30T08:00:00"}, "created_at: has no timezone"),
        ({"created_at": "2026-11-30T08:00:00+01:00"}, "created_at: is not in UTC"),
    ],
)
def test_a_problem_names_its_field(changes: dict[str, Any], expected: str) -> None:
    [problem] = problems(manifest_data(**changes))

    assert problem.startswith(expected)


@pytest.mark.parametrize(
    ("model", "expected"),
    [
        ({**CLI_MODEL, "command": []}, "model.command: must be a non-empty list of strings"),
        ({**CLI_MODEL, "batch_size": 0}, "model.batch_size: must be a positive integer, not 0"),
        ({**CLI_MODEL, "batch_size": True}, "model.batch_size: must be a positive integer"),
        ({**CLI_MODEL, "timeout": -1}, "model.timeout: must be a positive number"),
        ({k: v for k, v in CLI_MODEL.items() if k != "timeout"}, "model.timeout: is required"),
        ({**MUSIBOT_MODEL, "pipeline": {"name": "x"}}, "model.pipeline.version: is required"),
        ({**MUSIBOT_MODEL, "concurrency": 2.5}, "model.concurrency: must be a positive integer"),
        (
            {**EXTERNAL_MANIFEST["model"], "command": ["x"]},
            "model.command: applies only to the cli runner",
        ),
    ],
)
def test_runner_fields(model: dict[str, Any], expected: str) -> None:
    [problem] = problems(manifest_data(model=model))

    assert problem.startswith(expected)


def test_a_manifest_that_is_not_an_object() -> None:
    assert problems([]) == ["must be a JSON object, not a list"]


def test_loading_an_invalid_manifest_raises_every_problem(tmp_path: Path) -> None:
    path = tmp_path / "prediction.json"
    path.write_text(json.dumps(manifest_data(split=None, model__name="a b")))

    with pytest.raises(InvalidManifest) as raised:
        PredictionManifest.load(path)

    assert [problem.field for problem in raised.value.problems] == ["model.name", "split"]


def test_loading_a_file_that_is_not_json(tmp_path: Path) -> None:
    path = tmp_path / "prediction.json"
    path.write_text("{")

    with pytest.raises(InvalidManifest, match="is not valid JSON"):
        PredictionManifest.load(path)
