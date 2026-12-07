"""The `musibot` runner, `musibench musibot-pipelines` and the signature rules.

The Musibot client is replaced by `FakeClient`, which answers like a
deployment: it filters a page's files with the output predicate, as
`process_pages` does, and returns one `BatchResult` per job.
"""

import json
import sys
from collections.abc import Callable, Generator, Iterable
from pathlib import Path
from typing import Any

import pytest
from musibot.client import (
    BatchResult,
    MusibotApiError,
    PageFile,
    Pipeline,
    PipelineExecutionFailed,
    PipelineListing,
    Signature,
)

from musibench.cli import run
from musibench.prediction import musibot_runner
from musibench.prediction.folder import PredictionFolder
from musibench.prediction.manifest import MusibotRunner
from musibench.prediction.signatures import UnusablePipeline, UsablePipeline, read_signature
from musibench.samples import SampleId, SubdivisionLevel
from musibench.workspace import Workspace

URL = "https://musibot.example/musibot/"

MZK_STAFF = Pipeline(
    name="mzk-staff",
    version="2",
    instances=1,
    signature=Signature(
        input=["Staves/{*s}/image.jpg"],
        output=["Staves/{*s}/transcription.musicxml", "Staves/{*s}/transcription.lmx?"],
    ),
)

MZK_PAGE = Pipeline(
    name="mzk-page",
    version="3",
    instances=1,
    signature=Signature(
        input=["image.jpg"],
        output=[
            "layout.json",
            "Staves/{*s}/image.jpg",
            "Staves/{*s}/transcription.musicxml",
            "transcription.musicxml",
        ],
    ),
)

PMCG_SLICE = Pipeline(
    name="pmcg-slice",
    version="1",
    instances=0,
    signature=Signature(input=["image.jpg", "layout.json"], output=["Staves/{*}/image.jpg"]),
)

Respond = Callable[[dict[str, bytes]], dict[str, bytes] | Exception]


class FakeClient:
    """Stands in for `MusibotClient`: `respond` makes a page's files from its inputs."""

    def __init__(self, respond: Respond, pipelines: tuple[Pipeline, ...] = ()) -> None:
        self.respond = respond
        self.pipelines = pipelines or (MZK_STAFF, MZK_PAGE, PMCG_SLICE)
        self.sent: list[dict[str, bytes]] = []
        self.concurrency: int | None = None

    def __enter__(self) -> "FakeClient":
        return self

    def __exit__(self, *exc: object) -> None:
        pass

    def list_pipelines(self) -> PipelineListing:
        return PipelineListing(pipelines=list(self.pipelines))

    def process_pages(
        self,
        jobs: Iterable[Any],
        pipeline: tuple[str, str],
        output: Callable[[PageFile], bool],
        *,
        concurrency: int,
    ) -> Generator[BatchResult[Any], None, None]:
        self.concurrency = concurrency
        for job in jobs:
            self.sent.append(job.input)
            answer = self.respond(job.input)
            if isinstance(answer, Exception):
                yield BatchResult(key=job.key, page_id="p", error=answer, seconds=2.0)
                continue
            page = {**job.input, **answer}  # the page also holds the uploaded inputs
            files = {path: data for path, data in page.items() if output(PageFile(path=path))}
            yield BatchResult(key=job.key, page_id="p", files=files, seconds=2.0)


def staff_transcriber(inputs: dict[str, bytes]) -> dict[str, bytes] | Exception:
    """Transcribes a staff; writes LMX only for staff 1, and fails on page-b staff 2."""
    [path] = inputs
    folder = path.rsplit("/", 1)[0]
    if inputs[path] == image_of("page-b/Staves/2"):
        return PipelineExecutionFailed("failed", page_id="p", execution_id=1, error="No notes")
    files = {f"{folder}/transcription.musicxml": b"<score-partwise/>", "debug.txt": b"log"}
    if folder == "Staves/1":
        files[f"{folder}/transcription.lmx"] = b"measure"
    return files


def image_of(relative: str) -> bytes:
    return (
        Path(__file__).parent / "data/datasets/Musibench.Fixture" / relative / "image.jpg"
    ).read_bytes()


def musibench(
    workspace: Workspace,
    monkeypatch: pytest.MonkeyPatch,
    client: FakeClient,
    *args: str,
) -> int:
    """Runs `musibench` in this process, connected to the fake client; the exit code."""
    monkeypatch.chdir(workspace.root)
    monkeypatch.setenv("MUSIBOT_URL", URL)
    monkeypatch.setenv("MUSIBOT_TOKEN", "secret")
    monkeypatch.setattr(musibot_runner, "connect", lambda url, token: client)
    monkeypatch.setattr(sys, "argv", ["musibench", *args])
    try:
        run.run()
    except SystemExit as exit:
        return int(exit.code or 0)
    return 0


def the_prediction(workspace: Workspace) -> PredictionFolder:
    [path] = workspace.predictions.iterdir()
    return PredictionFolder(path)


def predict_staves(
    workspace: Workspace, monkeypatch: pytest.MonkeyPatch, client: FakeClient, *options: str
) -> int:
    return musibench(
        workspace,
        monkeypatch,
        client,
        "predict",
        "--pipeline",
        "mzk-staff@2",
        "--dataset",
        "Musibench.Fixture",
        *options,
    )


# === signatures ===


@pytest.mark.parametrize(
    ("inputs", "outputs", "expected"),
    [
        (
            ["image.jpg"],
            ["layout.json", "Staves/{*s}/image.jpg", "transcription.musicxml"],
            UsablePipeline(
                SubdivisionLevel.PAGE, ("image.jpg",), ("layout.json", "transcription.musicxml"), ()
            ),
        ),
        (
            ["Staves/{staff}/image.jpg"],
            ["Staves/{staff}/transcription.musicxml", "Staves/{staff}/transcription.lmx"],
            UsablePipeline(
                SubdivisionLevel.STAVES,
                ("image.jpg",),
                ("transcription.musicxml", "transcription.lmx"),
                (),
            ),
        ),
        (
            ["Staves/{*s}/image.jpg"],
            ["Staves/{*s}/transcription.musicxml", "Staves/{*s}/transcription.lmx?"],
            UsablePipeline(
                SubdivisionLevel.STAVES,
                ("image.jpg",),
                ("transcription.musicxml",),
                ("transcription.lmx",),
            ),
        ),
        (
            ["Systems/{s}/image.jpg", "Systems/{s}/layout.json?"],
            ["Systems/{s}/transcription.musicxml", "Systems/{other}/x.musicxml"],
            UsablePipeline(
                SubdivisionLevel.SYSTEMS, ("image.jpg",), ("transcription.musicxml",), ()
            ),
        ),
        (
            ["image.jpg", "layout.json"],
            ["Staves/{*}/image.jpg"],
            "writes nothing at the level it reads",
        ),
        (
            ["layout.json", "Staves/{*}/image.jpg", "Staves/{*}/transcription.musicxml"],
            ["transcription.musicxml"],
            "reads several subdivision levels at once",
        ),
        (["Staves/{*}/image.jpg"], ["Staves/{*}/a.txt"], "its inputs are not tied to one sample"),
        (["Staves/{}/image.jpg"], ["Staves/{}/a.txt"], "its inputs are not tied to one sample"),
        (
            ["Staves/{a}/image.jpg", "Staves/{b}/image.jpg"],
            ["Staves/{a}/a.txt"],
            "its inputs are not tied to one sample",
        ),
        (["image.jpg?"], ["a.txt"], "reads no file of a sample"),
        ([], ["a.txt"], "reads no file of a sample"),
        (
            ["Systems/{s}/Staves/{t}/image.jpg"],
            ["a.txt"],
            "reads a path Musibench does not understand: Systems/{s}/Staves/{t}/image.jpg",
        ),
        (
            ["Pages/{s}/image.jpg"],
            ["a.txt"],
            "reads a path Musibench does not understand: Pages/{s}/image.jpg",
        ),
        (["image.jpg"], ["a.txt?"], "may write nothing at the level it reads"),
    ],
)
def test_reading_a_signature(
    inputs: list[str], outputs: list[str], expected: UsablePipeline | str
) -> None:
    read = read_signature(inputs, outputs)
    if isinstance(expected, str):
        assert read == UnusablePipeline(expected)
    else:
        assert read == expected


def test_the_listing(
    workspace: Workspace, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    assert (
        musibench(workspace, monkeypatch, FakeClient(staff_transcriber), "musibot-pipelines") == 0
    )
    assert capsys.readouterr().out.splitlines() == [
        f"Pipelines at {URL}",
        "",
        "PIPELINE     LEVEL   INPUT      OUTPUTS",
        "mzk-staff@2  Staves  image.jpg  transcription.musicxml, transcription.lmx?",
        "mzk-page@3   Page    image.jpg  layout.json, transcription.musicxml",
        "pmcg-slice@1  not usable: writes nothing at the level it reads"
        "   (nothing runs it at the moment)",
    ]


def test_without_settings(
    workspace: Workspace, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(workspace.root)
    monkeypatch.delenv("MUSIBOT_URL", raising=False)
    monkeypatch.delenv("MUSIBOT_TOKEN", raising=False)
    monkeypatch.setattr(sys, "argv", ["musibench", "musibot-pipelines"])
    with pytest.raises(SystemExit) as exit:
        run.run()
    assert exit.value.code == 1
    assert capsys.readouterr().err.startswith("MUSIBOT_URL and MUSIBOT_TOKEN are not set.")


def test_a_refused_token(
    workspace: Workspace, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    client = FakeClient(staff_transcriber)

    def refuse() -> PipelineListing:
        raise MusibotApiError("unauthorized", status_code=401)

    monkeypatch.setattr(client, "list_pipelines", refuse)
    assert predict_staves(workspace, monkeypatch, client) == 1
    assert "refused the token (HTTP 401)" in capsys.readouterr().err
    assert not workspace.predictions.exists()


# === a prediction ===


def test_a_staff_level_prediction(
    workspace: Workspace, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    client = FakeClient(staff_transcriber)
    assert predict_staves(workspace, monkeypatch, client, "--concurrency", "2") == 0
    folder = the_prediction(workspace)

    # each staff on its own Musibot page, at its own path, with the image only
    assert sorted(path for page in client.sent for path in page) == [
        "Staves/1/image.jpg",
        "Staves/1/image.jpg",
        "Staves/2/image.jpg",
        "Staves/2/image.jpg",
    ]
    assert client.concurrency == 2
    assert folder.path.name.startswith("mzk-staff-2__Musibench.Fixture__Staves__")

    manifest = folder.manifest
    assert manifest.runner == MusibotRunner("mzk-staff", "2", URL, 2)
    assert manifest.subdivision_level is SubdivisionLevel.STAVES
    assert manifest.input_files == ("image.jpg",)
    # the optional LMX is declared, as staff 1 of page-a and page-b has it
    assert manifest.output_files == ("transcription.musicxml", "transcription.lmx")

    staff = folder.sample_folder(SampleId("page-a", "1"))
    assert sorted(path.name for path in staff.iterdir()) == [
        "execution.json",
        "transcription.lmx",
        "transcription.musicxml",
    ]
    assert not (folder.pages_path / "page-a" / "debug.txt").exists()
    failed = json.loads(
        (folder.sample_folder(SampleId("page-b", "2")) / "execution.json").read_text()
    )
    assert failed == {"seconds": 2.0, "error": "No notes"}

    out = capsys.readouterr().out
    assert "[4/4] page-b/2 in 2.0 s, failed: No notes" in out
    assert "Declared the optional transcription.lmx, which some samples have." in out
    assert "Dropped 3 files the pipeline wrote outside the sample's own folder" in out


def test_a_page_level_prediction_keeps_intermediate_files(
    workspace: Workspace, monkeypatch: pytest.MonkeyPatch
) -> None:
    def page_recognizer(inputs: dict[str, bytes]) -> dict[str, bytes]:
        return {
            "layout.json": b"{}",
            "transcription.musicxml": b"<score-partwise/>",
            "Staves/7/image.jpg": b"cut out",
        }

    client = FakeClient(page_recognizer)
    code = musibench(
        workspace,
        monkeypatch,
        client,
        "predict",
        "--pipeline",
        "mzk-page@3",
        "--dataset",
        "Musibench.Fixture",
    )
    assert code == 0
    folder = the_prediction(workspace)
    assert folder.manifest.output_files == ("layout.json", "transcription.musicxml")
    page = folder.sample_folder(SampleId("page-a", None))
    assert (page / "Staves" / "7" / "image.jpg").read_bytes() == b"cut out"
    assert not (page / "image.jpg").exists()
    assert all(list(page) == ["image.jpg"] for page in client.sent)


def test_resume_sends_the_samples_missing_a_required_output(
    workspace: Workspace, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    assert predict_staves(workspace, monkeypatch, FakeClient(staff_transcriber)) == 0
    folder = the_prediction(workspace)

    # the staves without LMX are complete: it is optional
    client = FakeClient(lambda inputs: {"Staves/2/transcription.musicxml": b"<score-partwise/>"})
    assert musibench(workspace, monkeypatch, client, "predict", "--resume", str(folder.path)) == 0
    assert client.sent == [{"Staves/2/image.jpg": image_of("page-b/Staves/2")}]
    assert "Resuming 1 of 4 samples" in capsys.readouterr().out
    execution = json.loads(
        (folder.sample_folder(SampleId("page-b", "2")) / "execution.json").read_text()
    )
    assert execution["error"] is None


def test_a_fatal_error_stops_the_run(
    workspace: Workspace, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    answers: list[dict[str, bytes] | Exception] = [
        {"Staves/1/transcription.musicxml": b"<score-partwise/>"},
        MusibotApiError("token revoked", status_code=401),
    ]
    client = FakeClient(lambda inputs: answers.pop(0))
    assert predict_staves(workspace, monkeypatch, client) == 1
    assert len(client.sent) == 2
    err = capsys.readouterr().err
    assert "Musibot stopped the run on page-a/2: token revoked" in err
    assert "musibench predict --resume" in err
    # the finished sample is kept, the one that met the error is not written
    folder = the_prediction(workspace)
    assert folder.existing_outputs(SampleId("page-a", "1")) == ["transcription.musicxml"]
    assert not folder.sample_folder(SampleId("page-a", "2")).exists()


@pytest.mark.parametrize(
    ("options", "expected"),
    [
        (("--pipeline", "mzk-staff"), "--pipeline takes NAME@VERSION"),
        (("--pipeline", "mzk-staff@2", "--level", "Page"), "not --level"),
        (("--pipeline", "mzk-staff@2", "--batch-size", "4"), "not --batch-size"),
        (("--pipeline", "mzk-staff@2", "--", "echo"), "not a command"),
    ],
)
def test_refused_options(
    workspace: Workspace,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    options: tuple[str, ...],
    expected: str,
) -> None:
    code = musibench(
        workspace,
        monkeypatch,
        FakeClient(staff_transcriber),
        "predict",
        "--dataset",
        "Musibench.Fixture",
        *options,
    )
    assert code == 2
    assert expected in capsys.readouterr().err


@pytest.mark.parametrize(
    ("pipeline", "expected"),
    [
        ("pmcg-slice@1", "pmcg-slice@1 cannot be used: it writes nothing at the level it reads."),
        ("mzk-staff@9", f"Musibot at {URL} has no pipeline mzk-staff@9. It has the versions 2."),
        (
            "nothing@1",
            f"Musibot at {URL} has no pipeline nothing@1. See musibench musibot-pipelines.",
        ),
    ],
)
def test_a_pipeline_that_cannot_be_used(
    workspace: Workspace,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    pipeline: str,
    expected: str,
) -> None:
    code = musibench(
        workspace,
        monkeypatch,
        FakeClient(staff_transcriber),
        "predict",
        "--pipeline",
        pipeline,
        "--dataset",
        "Musibench.Fixture",
    )
    assert code == 1
    assert capsys.readouterr().err.strip() == expected
    assert not workspace.predictions.exists()
