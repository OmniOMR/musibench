"""Tests for finding things in a prediction folder."""

import json
from pathlib import Path

import pytest
from conftest import manifest_data, write_outputs, write_prediction

from musibench.prediction.folder import Execution, InvalidExecution, PredictionFolder
from musibench.samples import SampleId
from musibench.workspace import Workspace


def staff_prediction(workspace: Workspace) -> PredictionFolder:
    return PredictionFolder(
        write_prediction(
            workspace,
            manifest_data(
                subdivision_level="Staves",
                output_files=["transcription.musicxml", "transcription.lmx"],
            ),
        )
    )


def test_sample_paths(workspace: Workspace) -> None:
    folder = staff_prediction(workspace)

    assert folder.predicted_file(SampleId("page-a", "2"), "transcription.lmx") == (
        folder.path / "pages" / "page-a" / "Staves" / "2" / "transcription.lmx"
    )


def test_existing_outputs_are_in_the_manifest_order(workspace: Workspace) -> None:
    folder = staff_prediction(workspace)
    write_outputs(folder.path, "page-a/Staves/1", "transcription.lmx", "transcription.musicxml")
    write_outputs(folder.path, "page-a/Staves/2", "transcription.lmx")

    assert folder.existing_outputs(SampleId("page-a", "1")) == [
        "transcription.musicxml",
        "transcription.lmx",
    ]
    assert folder.existing_outputs(SampleId("page-a", "2")) == ["transcription.lmx"]
    assert folder.existing_outputs(SampleId("page-b", "1")) == []


def test_undeclared_files_leave_out_execution_json_and_subfolders(workspace: Workspace) -> None:
    folder = staff_prediction(workspace)
    write_outputs(folder.path, "page-a/Staves/1", "transcription.lmx", "image.musicxml")
    write_outputs(folder.path, "page-a/Staves/1/crops", "crop.png")
    folder.write_execution(SampleId("page-a", "1"), Execution(seconds=1.5, error=None))

    assert folder.undeclared_files(SampleId("page-a", "1")) == ["image.musicxml"]


def test_sample_folders_on_disk_are_only_at_the_level(workspace: Workspace) -> None:
    folder = staff_prediction(workspace)
    write_outputs(folder.path, "page-a/Staves/1", "transcription.lmx")
    write_outputs(folder.path, "page-a/Systems/1", "transcription.lmx")
    write_outputs(folder.path, "page-z", "transcription.lmx")

    assert folder.sample_folders_on_disk() == [SampleId("page-a", "1")]
    assert folder.page_folders_on_disk() == ["page-a", "page-z"]


def test_page_level_sample_folders(workspace: Workspace) -> None:
    folder = PredictionFolder(write_prediction(workspace, manifest_data()))
    write_outputs(folder.path, "page-a", "transcription.musicxml")
    write_outputs(folder.path, "page-a/Staves/1", "transcription.musicxml")

    assert folder.sample_folders_on_disk() == [SampleId("page-a", None)]


def test_an_empty_prediction(workspace: Workspace) -> None:
    folder = staff_prediction(workspace)

    assert folder.sample_folders_on_disk() == []
    assert folder.page_folders_on_disk() == []
    assert folder.binding_folders() == []
    assert folder.read_execution(SampleId("page-a", "1")) is None


def test_execution_round_trip(workspace: Workspace) -> None:
    folder = staff_prediction(workspace)
    sample = SampleId("page-a", "1")

    folder.write_execution(sample, Execution(seconds=1.73, error="exit code 1"))

    assert json.loads(folder.execution_path(sample).read_text()) == {
        "seconds": 1.73,
        "error": "exit code 1",
    }
    assert folder.read_execution(sample) == Execution(seconds=1.73, error="exit code 1")


def test_execution_fields_may_be_omitted(tmp_path: Path) -> None:
    path = tmp_path / "execution.json"
    path.write_text("{}")

    assert Execution.load(path) == Execution(seconds=None, error=None)


@pytest.mark.parametrize(
    "text",
    ["[]", '{"seconds": -1}', '{"seconds": "1.2"}', '{"error": 1}', "not json"],
)
def test_invalid_execution(text: str, tmp_path: Path) -> None:
    path = tmp_path / "execution.json"
    path.write_text(text)

    with pytest.raises(InvalidExecution):
        Execution.load(path)


def test_binding_folders(workspace: Workspace) -> None:
    folder = staff_prediction(workspace)
    (folder.metrics_path / "time").mkdir(parents=True)
    (folder.metrics_path / "failures__transcription.lmx").mkdir()

    assert [path.name for path in folder.binding_folders()] == [
        "failures__transcription.lmx",
        "time",
    ]
