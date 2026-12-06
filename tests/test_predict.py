"""Tests for the `cli` runner and `musibench predict`, with a made-up model."""

import json
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

import pytest
from conftest import DATA, manifest_data, write_prediction

from musibench.prediction.cli_runner import format_seconds, tail
from musibench.prediction.folder import PredictionFolder
from musibench.prediction.manifest import CliRunner, ExternalRunner, PredictionManifest
from musibench.samples import SampleId
from musibench.workspace import Workspace

FAKE_MODEL = [sys.executable, str(DATA / "fake_model.py")]

STAVES = [
    SampleId("page-a", "1"),
    SampleId("page-a", "2"),
    SampleId("page-b", "1"),
    SampleId("page-b", "2"),
]


def musibench(workspace: Workspace, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "musibench", *args],
        cwd=workspace.root,
        capture_output=True,
        text=True,
    )


def predict(
    workspace: Workspace, *model_options: str, options: tuple[str, ...] = ()
) -> subprocess.CompletedProcess[str]:
    """`musibench predict` of the fake model on the staves of the fixture dataset."""
    return musibench(
        workspace,
        "predict",
        "--model",
        "fake-1",
        "--dataset",
        "Musibench.Fixture",
        "--level",
        "Staves",
        "--output",
        "transcription.musicxml",
        *options,
        "--",
        *FAKE_MODEL,
        *model_options,
    )


def summary(stdout: str) -> list[str]:
    """The counts printed after `Predicted ...`, without the warnings that follow."""
    lines = stdout.splitlines()
    start = next(i for i, line in enumerate(lines) if line.startswith("Predicted")) + 1
    end = next((i for i in range(start, len(lines)) if not lines[i]), len(lines))
    return lines[start:end]


def the_prediction(workspace: Workspace) -> PredictionFolder:
    [path] = workspace.predictions.iterdir()
    return PredictionFolder(path)


# === a prediction ===


def test_a_prediction(workspace: Workspace) -> None:
    result = predict(workspace, "--output", "transcription.musicxml", options=("--batch-size", "3"))

    assert result.returncode == 0, result.stderr
    folder = the_prediction(workspace)
    assert folder.path.name.startswith("fake-1__Musibench.Fixture__Staves__")
    lines = result.stdout.splitlines()
    assert lines[0] == f"Prediction: predictions/{folder.path.name}"
    assert lines[1].startswith("[1/2] 3 samples in ")
    assert lines[2].startswith("[2/2] 1 samples in ")
    assert lines[4].startswith(
        "Predicted 4 samples of Musibench.Fixture (test split, Staves level) in 2 calls, "
    )
    assert summary(result.stdout) == ["  4 complete"]

    for sample in STAVES:
        # the model was given a copy of the input, and nothing else
        given = folder.predicted_file(sample, "transcription.musicxml").read_text()
        assert json.loads(given) == ["image.jpg"]
        assert sorted(path.name for path in folder.sample_folder(sample).iterdir()) == [
            "execution.json",
            "transcription.musicxml",
        ]
        execution = folder.read_execution(sample)
        assert execution is not None
        assert execution.error is None
        assert execution.seconds is not None and execution.seconds > 0


def test_the_manifest_records_the_options(workspace: Workspace) -> None:
    result = predict(
        workspace,
        "--output",
        "transcription.musicxml",
        options=("--batch-size", "2", "--timeout", "60", "--input", "image.jpg"),
    )

    assert result.returncode == 0, result.stderr
    manifest = the_prediction(workspace).manifest
    assert manifest.model_name == "fake-1"
    assert manifest.runner == CliRunner(
        command=(*FAKE_MODEL, "--output", "transcription.musicxml"), batch_size=2, timeout=60.0
    )
    assert manifest.dataset_name == "Musibench.Fixture"
    assert manifest.dataset_version == "1.0"
    assert manifest.split == "test"
    assert manifest.splits_file == "splits.json"
    assert manifest.input_files == ("image.jpg",)
    assert manifest.output_files == ("transcription.musicxml",)


def test_a_sample_missing_an_output_gets_the_error(workspace: Workspace) -> None:
    result = predict(
        workspace,
        "--output",
        "transcription.musicxml",
        "--skip",
        "page-b/Staves/2",
        "--stderr",
        "something went wrong",
        "--exit",
        "1",
    )

    assert result.returncode == 0, result.stderr
    assert summary(result.stdout) == [
        "  3 complete",
        "  1 missing transcription.musicxml",
    ]
    folder = the_prediction(workspace)
    execution = folder.read_execution(SampleId("page-b", "2"))
    assert execution is not None
    assert execution.error == (
        "exit code 1, did not write transcription.musicxml\nsomething went wrong"
    )
    # the samples of the same call that have their output get no error
    execution = folder.read_execution(SampleId("page-a", "1"))
    assert execution is not None and execution.error is None


def test_everything_but_the_inputs_is_moved(workspace: Workspace) -> None:
    result = predict(
        workspace,
        "--output",
        "transcription.musicxml",
        "--extra",
        "image.musicxml",
        "--intermediate",
    )

    assert result.returncode == 0, result.stderr
    folder = the_prediction(workspace)
    sample = folder.sample_folder(SampleId("page-a", "1"))
    assert (sample / "image.musicxml").is_file()
    assert (sample / "Staves" / "1" / "transcription.musicxml").is_file()
    assert not (sample / "image.jpg").exists()
    # the summary warns about the undeclared file, not about the subfolder
    assert "image.musicxml (4 samples)" in result.stdout


def test_a_call_that_times_out_is_killed_with_what_it_started(workspace: Workspace) -> None:
    # A shell that starts the model, as an adapter script does. Killing only
    # the shell would leave the model sleeping, holding the error output open.
    command = " ".join(FAKE_MODEL) + ' --output transcription.musicxml --sleep 30 "$@"'
    start = time.monotonic()
    result = musibench(
        workspace,
        "predict",
        "--model",
        "fake-1",
        "--dataset",
        "Musibench.Fixture",
        "--level",
        "Staves",
        "--output",
        "transcription.musicxml",
        "--timeout",
        "1",
        "--",
        "sh",
        "-c",
        command,
        "sh",
    )

    assert time.monotonic() - start < 15
    assert result.returncode == 0, result.stderr
    assert "killed after 1.0 s (--timeout)" in result.stdout
    execution = the_prediction(workspace).read_execution(SampleId("page-a", "1"))
    assert execution is not None
    assert execution.error == "killed after 1.0 s (--timeout), did not write transcription.musicxml"


def test_an_interrupted_run_keeps_the_finished_batches(workspace: Workspace) -> None:
    command = " ".join(FAKE_MODEL) + ' --output transcription.musicxml --sleep 3 "$@"'
    process = subprocess.Popen(
        [
            *[sys.executable, "-m", "musibench", "predict", "--model", "fake-1"],
            *["--dataset", "Musibench.Fixture", "--level", "Staves"],
            *["--output", "transcription.musicxml", "--batch-size", "2"],
            *["--", "sh", "-c", command, "sh"],
        ],
        cwd=workspace.root,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        env={**os.environ, "PYTHONUNBUFFERED": "1"},
        # a child started from a non-interactive shell may inherit an ignored SIGINT
        preexec_fn=lambda: signal.signal(signal.SIGINT, signal.SIG_DFL),
    )
    assert process.stdout is not None
    for line in process.stdout:
        if line.startswith("[1/2]"):
            break
    time.sleep(0.5)  # into the second call
    process.send_signal(signal.SIGINT)
    _, error_output = process.communicate(timeout=10)

    assert process.returncode == 130
    folder = the_prediction(workspace)
    assert f"musibench predict --resume predictions/{folder.path.name}" in error_output
    # the first batch is kept, the interrupted one left no trace
    assert [sample.page for sample in folder.sample_folders_on_disk()] == ["page-a", "page-a"]
    assert not (folder.pages_path / "page-b").exists()


# === resuming ===


def test_resume_runs_only_the_incomplete_samples(workspace: Workspace, tmp_path: Path) -> None:
    calls = tmp_path / "calls.jsonl"
    first = predict(
        workspace, "--output", "transcription.musicxml", "--skip", "page-b", "--calls", str(calls)
    )
    assert first.returncode == 0, first.stderr
    folder = the_prediction(workspace)

    # fix the model by hand: resume reruns the command recorded in the manifest
    manifest = json.loads(folder.manifest_path.read_text())
    manifest["model"]["command"] = [
        *FAKE_MODEL,
        "--output",
        "transcription.musicxml",
        "--calls",
        str(calls),
    ]
    folder.manifest_path.write_text(json.dumps(manifest))

    result = musibench(workspace, "predict", "--resume", str(folder.path))

    assert result.returncode == 0, result.stderr
    assert result.stdout.splitlines()[0] == f"Resuming 2 of 4 samples in {folder.path}"
    assert summary(result.stdout) == ["  4 complete"]
    second_call = json.loads(calls.read_text().splitlines()[1])
    assert [Path(path).relative_to(Path(path).parents[2]).as_posix() for path in second_call] == [
        "page-b/Staves/1",
        "page-b/Staves/2",
    ]
    execution = folder.read_execution(SampleId("page-b", "1"))
    assert execution is not None and execution.error is None


def test_resume_with_nothing_to_do(workspace: Workspace) -> None:
    assert predict(workspace, "--output", "transcription.musicxml").returncode == 0
    folder = the_prediction(workspace)

    result = musibench(workspace, "predict", "--resume", str(folder.path))

    assert result.returncode == 0, result.stderr
    assert result.stdout.startswith("Nothing to resume: every sample of Musibench.Fixture 1.0")


def test_resume_takes_no_other_options(workspace: Workspace) -> None:
    result = musibench(workspace, "predict", "--resume", "predictions/x", "--model", "y")

    assert result.returncode == 2
    assert "--resume takes everything from the prediction's manifest, not --model" in result.stderr


def test_an_external_prediction_cannot_be_resumed(workspace: Workspace) -> None:
    path = write_prediction(workspace, manifest_data())

    result = musibench(workspace, "predict", "--resume", str(path))

    assert result.returncode == 1
    assert "made by the external runner, which cannot be resumed" in result.stderr
    assert PredictionManifest.load(path / "prediction.json").runner == ExternalRunner()


# === refused before anything is written ===


@pytest.mark.parametrize(
    ("options", "expected"),
    [
        (("--model", "a b"), "--model: must be path-safe"),
        (("--output", "image.jpg"), "--output: 'image.jpg' is also an input file"),
        (("--batch-size", "0"), "--batch-size: must be a positive integer"),
        (("--split", "dev"), "has no split 'dev'"),
        (("--dataset", "UFAL.Nothing"), "There is no dataset UFAL.Nothing"),
        (("--level", "Systems"), "has no samples at the Systems level"),
    ],
)
def test_refused_options(workspace: Workspace, options: tuple[str, ...], expected: str) -> None:
    # later options override the earlier ones of `predict`, except the repeatable --output
    result = predict(workspace, options=options)

    assert result.returncode != 0
    assert expected in result.stderr
    assert not workspace.predictions.exists()


def test_a_command_that_cannot_run(workspace: Workspace) -> None:
    result = musibench(
        workspace,
        "predict",
        "--model",
        "m",
        "--dataset",
        "Musibench.Fixture",
        "--level",
        "Staves",
        "--output",
        "transcription.musicxml",
        "--",
        "adapters/nothing.sh",
    )

    assert result.returncode == 1
    assert "Cannot run adapters/nothing.sh: no such executable" in result.stderr
    assert not workspace.predictions.exists()


def test_a_new_prediction_needs_its_options(workspace: Workspace) -> None:
    result = musibench(workspace, "predict", "--model", "m")

    assert result.returncode == 2
    assert "needs --dataset, --level, --output, the command after --" in result.stderr


# === helpers ===


def test_tail_keeps_the_last_lines() -> None:
    text = "\n".join(f"line {number}" for number in range(100)) + "\n\n"

    assert tail(text).splitlines() == [f"line {number}" for number in range(80, 100)]


@pytest.mark.parametrize(
    ("seconds", "expected"),
    [(0.42, "0.4 s"), (12.4, "12 s"), (150, "2 min"), (3900, "1 h 5 min")],
)
def test_format_seconds(seconds: float, expected: str) -> None:
    assert format_seconds(seconds) == expected
