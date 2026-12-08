"""Tests for checking a prediction folder, and the `musibench check` command."""

import subprocess
import sys
from pathlib import Path

import pytest
from conftest import manifest_data, write_outputs, write_prediction

from musibench.prediction.check import PredictionUnusable, check_prediction
from musibench.prediction.folder import PredictionFolder
from musibench.samples import SampleId
from musibench.workspace import Workspace


def check(workspace: Workspace, prediction: Path) -> list[str]:
    """The problems of an unusable prediction."""
    with pytest.raises(PredictionUnusable) as raised:
        check_prediction(PredictionFolder(prediction), workspace)
    return raised.value.problems


# === usable predictions ===


def test_a_complete_external_prediction(workspace: Workspace) -> None:
    prediction = write_prediction(workspace, manifest_data())
    for page in ["page-a", "page-b", "page-d"]:
        write_outputs(prediction, page, "transcription.musicxml")

    report = check_prediction(PredictionFolder(prediction), workspace)

    assert report.complete == 3
    assert report.missing() == {"transcription.musicxml": 0}
    assert report.describe() == "Musibench.Fixture 1.0 (test split, Page level, 3 samples)"
    # the split names a page that is not on disk, which is worth knowing but not an error
    assert report.warnings == [
        "The split names 1 page that is not in the dataset: page-gone",
    ]


def test_missing_outputs_are_counted_per_file(workspace: Workspace) -> None:
    prediction = write_prediction(
        workspace,
        manifest_data(
            subdivision_level="Staves",
            output_files=["transcription.musicxml", "transcription.lmx"],
        ),
    )
    write_outputs(prediction, "page-a/Staves/1", "transcription.musicxml", "transcription.lmx")
    write_outputs(prediction, "page-a/Staves/2", "transcription.lmx")

    report = check_prediction(PredictionFolder(prediction), workspace)

    assert report.outputs == {
        SampleId("page-a", "1"): ["transcription.musicxml", "transcription.lmx"],
        SampleId("page-a", "2"): ["transcription.lmx"],
        SampleId("page-b", "1"): [],
        SampleId("page-b", "2"): [],
    }
    assert report.complete == 1
    assert report.missing() == {"transcription.musicxml": 3, "transcription.lmx": 2}
    assert report.summary_lines() == [
        "  1 complete",
        "  3 missing transcription.musicxml",
        "  2 missing transcription.lmx",
    ]
    assert report.warnings == [
        "The split names 1 page that is not in the dataset: page-gone",
        "1 sample at the Staves level lacks an input file (image.jpg), "
        "so it is not part of the prediction: page-b/3",
    ]


def test_folders_and_files_that_are_probably_mistakes(workspace: Workspace) -> None:
    prediction = write_prediction(workspace, manifest_data(subdivision_level="Staves"))
    # a page of another split, a staff the gold does not have, a misnamed output,
    # and intermediate outputs at another level, which are fine
    write_outputs(prediction, "page-c/Staves/1", "transcription.musicxml")
    write_outputs(prediction, "page-a/Staves/7", "transcription.musicxml")
    write_outputs(prediction, "page-a/Staves/1", "image.musicxml")
    write_outputs(prediction, "page-a/Staves/2", "image.musicxml")
    write_outputs(prediction, "page-a/Systems/1", "transcription.musicxml")
    write_outputs(prediction, "page-a", "transcription.musicxml")

    report = check_prediction(PredictionFolder(prediction), workspace)

    assert report.warnings[2:] == [
        "1 folder in pages/ is not a page of the test split, so evaluation ignores it: page-c",
        "1 folder at the Staves level in pages/ is not a sample of the prediction, "
        "so evaluation ignores it: pages/page-a/Staves/7",
        "Sample folders hold files that are not among the output files of prediction.json "
        "(a wrong file name?): image.musicxml (2 samples)",
    ]


def test_an_unreadable_execution_json_is_a_warning(workspace: Workspace) -> None:
    prediction = write_prediction(workspace, manifest_data())
    write_outputs(prediction, "page-a", "transcription.musicxml")
    (prediction / "pages" / "page-a" / "execution.json").write_text('{"seconds": "fast"}')

    report = check_prediction(PredictionFolder(prediction), workspace)

    assert "1 execution.json file cannot be read" in report.warnings[-1]
    assert "page-a (seconds must be" in report.warnings[-1]


def test_a_different_minor_version_is_a_warning(workspace: Workspace) -> None:
    prediction = write_prediction(workspace, manifest_data(dataset__version="1.3"))

    report = check_prediction(PredictionFolder(prediction), workspace)

    assert "made on Musibench.Fixture 1.3, but datasets/ holds version 1.0" in report.warnings[0]


def test_an_empty_selection_is_a_warning(workspace: Workspace) -> None:
    prediction = write_prediction(workspace, manifest_data(subdivision_level="Systems"))

    report = check_prediction(PredictionFolder(prediction), workspace)

    assert report.selection.samples == []
    assert "has no samples at the Systems level" in report.warnings[-1]


# === unusable predictions ===


def test_a_folder_without_a_manifest(workspace: Workspace, tmp_path: Path) -> None:
    [problem] = check(workspace, tmp_path)

    assert "is not a prediction folder: it has no prediction.json" in problem


def test_a_folder_that_does_not_exist(workspace: Workspace, tmp_path: Path) -> None:
    [problem] = check(workspace, tmp_path / "nothing")

    assert problem.startswith("There is no folder")


def test_an_invalid_manifest_lists_every_problem(workspace: Workspace) -> None:
    prediction = write_prediction(workspace, manifest_data(model__runner="local", split=None))

    assert check(workspace, prediction) == [
        "prediction.json: model.runner: must be one of cli, musibot, external, not 'local'",
        "prediction.json: split: is required",
    ]


def test_a_dataset_that_is_not_there(workspace: Workspace) -> None:
    prediction = write_prediction(workspace, manifest_data(dataset__name="UFAL.Nothing"))

    [problem] = check(workspace, prediction)

    assert problem.startswith("There is no dataset UFAL.Nothing in")
    assert "(there is Musibench.Fixture)" in problem


def test_a_workspace_without_datasets(tmp_path: Path) -> None:
    workspace = Workspace(tmp_path / "empty")
    workspace.root.mkdir()
    prediction = write_prediction(workspace, manifest_data())

    [problem] = check(workspace, prediction)

    assert "There is no datasets folder" in problem


def test_a_different_major_version_is_refused(workspace: Workspace) -> None:
    prediction = write_prediction(workspace, manifest_data(dataset__version="2.0"))

    [problem] = check(workspace, prediction)

    assert "made on Musibench.Fixture 2.0, but datasets/ holds version 1.0" in problem


def test_a_split_that_is_not_there(workspace: Workspace) -> None:
    prediction = write_prediction(workspace, manifest_data(split__name="dev"))

    [problem] = check(workspace, prediction)

    assert "has no split 'dev'" in problem


# === the commands ===


def musibench(workspace: Workspace, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "musibench", *args],
        cwd=workspace.root,
        capture_output=True,
        text=True,
    )


def test_the_check_command(workspace: Workspace) -> None:
    prediction = write_prediction(
        workspace,
        manifest_data(subdivision_level="Staves"),
    )
    write_outputs(prediction, "page-a/Staves/1", "transcription.musicxml")

    result = musibench(workspace, "check", "predictions/my-prediction")

    assert result.returncode == 0, result.stderr
    assert result.stdout.splitlines()[:3] == [
        "Checked my-model-2026-11-30 on Musibench.Fixture 1.0 "
        "(test split, Staves level, 4 samples)",
        "  1 complete",
        "  3 missing transcription.musicxml",
    ]
    assert "Warnings:" in result.stdout


def test_the_check_command_fails_on_an_unusable_prediction(workspace: Workspace) -> None:
    write_prediction(workspace, manifest_data(subdivision_level="Measures"))

    result = musibench(workspace, "check", "predictions/my-prediction")

    assert result.returncode == 1
    assert result.stdout == ""
    assert result.stderr.splitlines() == [
        "The prediction predictions/my-prediction cannot be evaluated:",
        "  prediction.json: subdivision_level: must be one of Page, Staves, Grandstaves, "
        "Systems, not 'Measures'",
    ]


def test_the_metrics_command(workspace: Workspace) -> None:
    result = musibench(workspace, "metrics")

    assert result.returncode == 0, result.stderr
    assert result.stdout.splitlines() == [
        "METRIC                 KIND           DEFAULT  GOLD FILES                        "
        "PREDICTED FILES",
        "omr-ned                comparison     yes      transcription.{musicxml,mei,krn}  "
        "transcription.{musicxml,mei,krn}",
        "collabscore-edit-rate  comparison     yes      transcription.{musicxml,mei,krn}  "
        "transcription.{musicxml,mei,krn}",
        "ser-lmx                introspection  yes      transcription.musicxml            "
        "transcription.lmx",
        "ser-kern               introspection  yes      transcription.krn                 "
        "transcription.krn",
        "tedn                   comparison     no       transcription.musicxml            "
        "transcription.musicxml",
    ]
