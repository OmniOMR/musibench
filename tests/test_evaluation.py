"""Tests for `musibench evaluate`: bindings, aggregation, incremental runs, the pseudo-metrics.

The end-to-end tests evaluate a staff-level prediction on the fixture dataset
with OMR-NED, which reads the fixture's small MusicXML files for real. Its
samples are page-a/1 (a copy of the gold), page-a/2 (not XML), page-b/1
(missing, with an error in execution.json) and page-b/2 (no gold).
"""

import json
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest
from conftest import DATA, FIXTURE_DATASET, manifest_data, write_prediction

from musibench.evaluation.aggregate import distribution, percentile
from musibench.evaluation.bindings import BindingError, MetricBinding, choose_bindings
from musibench.evaluation.evaluate import evaluate
from musibench.evaluation.run import MetricBug, evaluate_task
from musibench.prediction.folder import Execution, PredictionFolder
from musibench.samples import SampleId
from musibench.workspace import Workspace

GOLD = DATA / "datasets" / FIXTURE_DATASET
OMR_NED = "omr-ned__transcription.musicxml__transcription.musicxml"


# === choosing bindings ===


def test_default_bindings() -> None:
    bindings = choose_bindings(
        None,
        ["transcription.musicxml", "transcription.lmx"],
        {"transcription.musicxml", "image.jpg"},
    )

    assert bindings == [
        MetricBinding("omr-ned", "transcription.musicxml", "transcription.musicxml"),
        MetricBinding("failures", None, "transcription.musicxml"),
        MetricBinding("failures", None, "transcription.lmx"),
        MetricBinding("time", None, "execution.json"),
    ]
    assert [binding.folder_name for binding in bindings] == [
        OMR_NED,
        "failures__transcription.musicxml",
        "failures__transcription.lmx",
        "time",
    ]


def test_the_gold_falls_back_to_a_file_the_dataset_has() -> None:
    [binding, *_] = choose_bindings(
        None, ["transcription.musicxml"], {"transcription.mei", "transcription.krn"}
    )

    assert binding.gold_file == "transcription.mei"


@pytest.mark.parametrize(
    ("option", "expected"),
    [
        ("omr-ned", MetricBinding("omr-ned", "transcription.musicxml", "transcription.musicxml")),
        (
            "omr-ned:transcription.mei",
            MetricBinding("omr-ned", "transcription.mei", "transcription.musicxml"),
        ),
        (
            "omr-ned:transcription.krn:transcription.musicxml",
            MetricBinding("omr-ned", "transcription.krn", "transcription.musicxml"),
        ),
    ],
)
def test_metric_options(option: str, expected: MetricBinding) -> None:
    bindings = choose_bindings(
        [option, option], ["transcription.musicxml"], {"transcription.musicxml"}
    )

    assert bindings[0] == expected
    assert [binding.metric for binding in bindings] == ["omr-ned", "failures", "time"]


@pytest.mark.parametrize(
    ("option", "expected"),
    [
        ("bleu", "There is no metric 'bleu'"),
        ("time", "time is always computed"),
        ("omr-ned:image.jpg", "omr-ned does not read the gold file image.jpg"),
        ("omr-ned:transcription.mei:transcription.mei", "is not an output file"),
        ("omr-ned::", "is not metric, metric:gold-file"),
    ],
)
def test_refused_metric_options(option: str, expected: str) -> None:
    with pytest.raises(BindingError, match=expected):
        choose_bindings([option], ["transcription.musicxml"], {"transcription.musicxml"})


def test_a_metric_that_reads_no_output() -> None:
    with pytest.raises(BindingError, match="accepts none of the output files"):
        choose_bindings(["omr-ned"], ["transcription.lmx"], set())


# === aggregation ===


def test_percentiles_interpolate_like_numpy() -> None:
    assert percentile([1.0, 2.0, 3.0, 4.0], 50) == 2.5
    assert percentile([1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0, 9.0, 10.0, 11.0], 10) == 2.0
    assert percentile([0.0, 10.0], 90) == 9.0
    assert distribution([]) is None
    assert distribution([0.5]) == {"min": 0.5, "p10": 0.5, "median": 0.5, "p90": 0.5, "max": 0.5}


# === the task function ===


def test_a_bug_in_a_metric_stops_with_the_sample(tmp_path: Path) -> None:
    gold = tmp_path / "gold.musicxml"
    gold.write_text("x")

    with pytest.raises(MetricBug, match="(?s)crashed on the sample page-a/1.*ZeroDivisionError"):
        evaluate_task(("fake_metrics", "Crashing", "page-a/1", gold, None))


# === end to end ===


@pytest.fixture
def prediction(workspace: Workspace) -> PredictionFolder:
    folder = PredictionFolder(
        write_prediction(workspace, manifest_data(subdivision_level="Staves"))
    )
    pages = folder.pages_path
    (pages / "page-a/Staves/1").mkdir(parents=True)
    shutil.copy(GOLD / "page-a/Staves/1/transcription.musicxml", pages / "page-a/Staves/1")
    (pages / "page-a/Staves/2").mkdir(parents=True)
    (pages / "page-a/Staves/2/transcription.musicxml").write_text("not xml at all")
    (pages / "page-b/Staves/2").mkdir(parents=True)
    shutil.copy(GOLD / "page-a/Staves/2/transcription.musicxml", pages / "page-b/Staves/2")

    folder.write_execution(SampleId("page-a", "1"), Execution(seconds=2.0, error=None))
    folder.write_execution(SampleId("page-a", "2"), Execution(seconds=4.0, error=None))
    folder.write_execution(SampleId("page-b", "1"), Execution(seconds=None, error="exit code 1"))
    return folder


def run(
    workspace: Workspace, folder: PredictionFolder, *options: str
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "musibench", "evaluate", str(folder.path), *options],
        cwd=workspace.root,
        capture_output=True,
        text=True,
    )


def samples(folder: PredictionFolder, binding: str) -> list[dict[str, Any]]:
    text = (folder.metrics_path / binding / "samples.jsonl").read_text()
    return [json.loads(line) for line in text.splitlines()]


def aggregates(folder: PredictionFolder, binding: str) -> dict[str, Any]:
    data: dict[str, Any] = json.loads(
        (folder.metrics_path / binding / "aggregates.json").read_text()
    )
    return data


def record(folder: PredictionFolder, binding: str) -> dict[str, Any]:
    data: dict[str, Any] = json.loads((folder.metrics_path / binding / "binding.json").read_text())
    return data


def test_an_evaluation(workspace: Workspace, prediction: PredictionFolder) -> None:
    result = run(workspace, prediction, "--jobs", "2")

    assert result.returncode == 0, result.stderr
    lines = samples(prediction, OMR_NED)
    assert [
        (line["page"], line["subdivision"], line["status"], line["reason"]) for line in lines
    ] == [
        ("page-a", "1", "ok", None),
        ("page-a", "2", "failed", "cannot parse"),
        ("page-b", "1", "failed", "missing file"),
        ("page-b", "2", "skipped", "no gold"),
    ]
    assert lines[0]["values"] == {"NED": 0.0}
    assert lines[1]["values"] == {"NED": 1.0}
    assert lines[1]["error"].startswith("ParseError")
    assert lines[1]["state"]["predicted_size"] == 0
    assert lines[3]["state"] is None and lines[3]["values"] == {"NED": None}
    assert lines[0]["diagnostics"] == "diagnostics/page-a/Staves/1/diagnostics.json"
    assert (prediction.metrics_path / OMR_NED / lines[0]["diagnostics"]).is_file()
    assert lines[2]["predicted_sha256"] is None and lines[2]["gold_sha256"] is not None

    split = aggregates(prediction, OMR_NED)["split"]
    assert (split["samples"], split["ok"], split["failed"], split["skipped"]) == (4, 1, 2, 1)
    # the copy adds no edits but both its sizes, a failure adds its gold to edits and sizes
    gold = [line["state"]["gold_size"] for line in lines[:3]]
    assert split["values"]["NED"] == pytest.approx(
        (gold[1] + gold[2]) / (2 * gold[0] + gold[1] + gold[2])
    )
    assert [page["page"] for page in aggregates(prediction, OMR_NED)["pages"]] == [
        "page-a",
        "page-b",
    ]

    binding = record(prediction, OMR_NED)
    assert binding["complete"] is True
    assert binding["metric_version"] == "1.0.0"
    assert binding["dependencies"]["musicdiff"] == "6.0"

    failures = samples(prediction, "failures__transcription.musicxml")
    assert [(line["status"], line["reason"]) for line in failures] == [
        ("ok", None),
        ("failed", "cannot parse"),
        ("failed", "missing file"),
        ("ok", None),
    ]
    assert list(failures[1]["error"]) == ["omr-ned"]
    assert failures[2]["error"] == {"execution": "exit code 1"}
    assert aggregates(prediction, "failures__transcription.musicxml")["split"]["values"] == {
        "failed": 2.0,
        "rate": 0.5,
    }

    time = aggregates(prediction, "time")["split"]
    assert time["values"] == {"total": 6.0, "mean": 3.0, "timed": 0.5}


def test_the_summary(workspace: Workspace, prediction: PredictionFolder) -> None:
    result = run(workspace, prediction, "--jobs", "1")

    assert result.returncode == 0, result.stderr
    ned = aggregates(prediction, OMR_NED)["split"]["values"]["NED"]
    start = result.stdout.index("Evaluated ")
    summary = result.stdout[start:].split("\n\nWarnings:")[0].splitlines()
    assert summary == [
        "Evaluated my-model-2026-11-30 on Musibench.Fixture (test split, Staves level, 4 samples)",
        "",
        "omr-ned   gold transcription.musicxml  vs. predicted transcription.musicxml",
        f"          NED {100 * ned:.2f} %   (1 of 4 samples skipped)",
        "failures  transcription.musicxml 2 (50.00 %)",
        "time      total 6.0 s   3.0 s per sample   (2 of 4 samples timed)",
    ]


def test_evaluating_again_computes_only_what_changed(
    workspace: Workspace, prediction: PredictionFolder
) -> None:
    assert run(workspace, prediction).returncode == 0
    first = record(prediction, OMR_NED)["evaluated_at"]
    failures_before = (
        (prediction.metrics_path / "failures__transcription.musicxml").stat().st_mtime_ns
    )

    again = run(workspace, prediction)
    assert again.returncode == 0, again.stderr
    assert (
        "omr-ned (gold transcription.musicxml vs. predicted transcription.musicxml): up to date"
        in again.stdout
    )
    assert record(prediction, OMR_NED)["evaluated_at"] == first
    assert (
        prediction.metrics_path / "failures__transcription.musicxml"
    ).stat().st_mtime_ns == failures_before

    # the model is fixed for one sample
    shutil.copy(
        GOLD / "page-a/Staves/2/transcription.musicxml",
        prediction.pages_path / "page-a/Staves/2/transcription.musicxml",
    )
    fixed = run(workspace, prediction)
    assert fixed.returncode == 0, fixed.stderr
    assert ": 1 sample to compute" in fixed.stdout
    lines = samples(prediction, OMR_NED)
    assert [line["status"] for line in lines] == ["ok", "ok", "failed", "skipped"]
    assert lines[1]["values"] == {"NED": 0.0}
    assert [line["status"] for line in samples(prediction, "failures__transcription.musicxml")] == [
        "ok",
        "ok",
        "failed",
        "ok",
    ]


def test_a_stale_metric_version_is_computed_from_scratch(
    workspace: Workspace, prediction: PredictionFolder
) -> None:
    assert run(workspace, prediction).returncode == 0
    path = prediction.metrics_path / OMR_NED / "binding.json"
    path.write_text(path.read_text().replace('"1.0.0"', '"0.9.0"'))

    result = run(workspace, prediction)

    assert result.returncode == 0, result.stderr
    assert "4 samples to compute (metric version 0.9.0 is stale, now 1.0.0)" in result.stdout
    assert record(prediction, OMR_NED)["metric_version"] == "1.0.0"


def test_an_interrupted_evaluation_continues(
    workspace: Workspace, prediction: PredictionFolder
) -> None:
    assert run(workspace, prediction).returncode == 0
    # as if interrupted after two samples, in the middle of writing the third
    binding = prediction.metrics_path / OMR_NED
    lines = (binding / "samples.jsonl").read_text().splitlines()
    (binding / "samples.jsonl").write_text("\n".join(lines[:2]) + "\n" + lines[2][:30])
    (binding / "aggregates.json").unlink()
    data = record(prediction, OMR_NED)
    (binding / "binding.json").write_text(json.dumps({**data, "complete": False}))

    result = run(workspace, prediction)

    assert result.returncode == 0, result.stderr
    assert ": 2 samples to compute" in result.stdout
    assert len(samples(prediction, OMR_NED)) == 4
    assert record(prediction, OMR_NED)["complete"] is True
    assert (binding / "aggregates.json").is_file()


def test_recompute(workspace: Workspace, prediction: PredictionFolder) -> None:
    assert run(workspace, prediction).returncode == 0

    result = run(workspace, prediction, "--recompute")

    assert result.returncode == 0, result.stderr
    assert "4 samples to compute (--recompute)" in result.stdout


def test_a_page_level_prediction_without_failures(workspace: Workspace) -> None:
    folder = PredictionFolder(write_prediction(workspace, manifest_data()))
    for page in ["page-a", "page-b"]:
        (folder.pages_path / page).mkdir(parents=True)
        shutil.copy(GOLD / page / "transcription.musicxml", folder.pages_path / page)

    evaluate(folder, workspace, None, recompute=False, jobs=1)

    split = aggregates(folder, OMR_NED)["split"]
    # page-d has no gold transcription
    assert (split["ok"], split["skipped"], split["values"]["NED"]) == (2, 1, 0.0)
    assert aggregates(folder, "time")["split"]["values"] == {
        "total": None,
        "mean": None,
        "timed": 0.0,
    }


def test_an_unusable_prediction(workspace: Workspace) -> None:
    folder = PredictionFolder(write_prediction(workspace, manifest_data(split__name="dev")))

    result = run(workspace, folder)

    assert result.returncode == 1
    assert "has no split 'dev'" in result.stderr


def test_a_wrong_metric_option(workspace: Workspace, prediction: PredictionFolder) -> None:
    result = run(workspace, prediction, "--metric", "bleu")

    assert result.returncode == 2
    assert "There is no metric 'bleu'" in result.stderr
    assert not prediction.metrics_path.exists()
