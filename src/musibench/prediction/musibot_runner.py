"""Running a Musibot pipeline, the `musibot` runner of `musibench predict`.

Implements docs/performing-prediction-with-musibot.md on top of
`MusibotClient.process_pages`, which keeps `--concurrency` Musibot pages in
flight, retries network trouble and deletes each page afterwards. Each sample
is one Musibot page holding its input files at the paths the signature expects
(docs/musibot-signatures.md). What the pipeline wrote replaces the sample's
folder in `pages/` only once it has been downloaded, as the results arrive.
"""

import contextlib
import shutil
import time
from collections.abc import Callable, Generator, Iterable, Iterator
from dataclasses import dataclass, replace
from pathlib import Path, PurePosixPath
from typing import Any, Protocol

from ..samples import GoldSample
from ..workspace import Workspace
from .cli_runner import format_seconds
from .folder import Execution, PredictionFolder
from .manifest import MusibotRunner, PredictionManifest
from .signatures import UsablePipeline, read_signature


class MusibotConnection(Protocol):
    """What the runner uses of `musibot.client.MusibotClient`; tests give a fake."""

    def list_pipelines(self) -> Any: ...

    def process_pages(
        self,
        jobs: Iterable[Any],
        pipeline: tuple[str, str],
        output: Callable[[Any], bool],
        *,
        concurrency: int,
    ) -> Generator[Any, None, None]: ...


class MusibotProblem(Exception):
    """Something that stops a prediction with Musibot, written for the user."""


def api_url(musibot_url: str) -> str:
    """The API of a deployment, given the address of its web UI."""
    return musibot_url.rstrip("/") + "/api"


def connect(musibot_url: str, token: str) -> Any:
    """A `MusibotClient` for the deployment; close it, or use it in a `with`."""
    from musibot.client import MusibotClient

    return MusibotClient(musibot_api_url=api_url(musibot_url), api_token=token)


def settings(workspace: Workspace) -> tuple[str, str]:
    """`MUSIBOT_URL` and `MUSIBOT_TOKEN`, or `MusibotProblem` naming what is missing."""
    url = workspace.setting("MUSIBOT_URL")
    token = workspace.setting("MUSIBOT_TOKEN")
    missing = [
        name for name, value in [("MUSIBOT_URL", url), ("MUSIBOT_TOKEN", token)] if not value
    ]
    if missing or url is None or token is None:
        raise MusibotProblem(
            f"{' and '.join(missing)} {'is' if len(missing) == 1 else 'are'} not set. Put "
            f"{'it' if len(missing) == 1 else 'them'} in {workspace.env_file} or in the "
            "environment, see docs/performing-prediction-with-musibot.md."
        )
    return url, token


def describe_error(error: BaseException) -> str:
    """What the pipeline said, when it failed, or else the client's message."""
    from musibot.client import PipelineExecutionFailed

    if isinstance(error, PipelineExecutionFailed) and error.error:
        return error.error.strip()
    return str(error).strip() or type(error).__name__


def is_fatal(error: BaseException) -> bool:
    """An error every other sample would get too: a bad token, a pipeline gone."""
    from musibot.client import MusibotApiError, PipelineNotAvailable

    return isinstance(error, PipelineNotAvailable) or (
        isinstance(error, MusibotApiError) and error.status_code in (401, 403)
    )


def list_pipelines(client: MusibotConnection, musibot_url: str) -> Any:
    """The listing, or `MusibotProblem` saying why there is none."""
    from musibot.client import MusibotError

    try:
        return client.list_pipelines()
    except MusibotError as error:
        status = getattr(error, "status_code", None)
        if status in (401, 403):
            raise MusibotProblem(
                f"Musibot at {musibot_url} refused the token (HTTP {status}). Check MUSIBOT_TOKEN."
            ) from error
        raise MusibotProblem(
            f"Cannot list the pipelines of Musibot at {musibot_url}: {error}"
        ) from error


def find_pipeline(
    client: MusibotConnection, musibot_url: str, name: str, version: str
) -> UsablePipeline:
    """The pipeline read by its signature, or `MusibotProblem` if it is missing or not usable."""
    listing = list_pipelines(client, musibot_url)
    for pipeline in listing.pipelines:
        if (pipeline.name, pipeline.version) == (name, version):
            read = read_signature(pipeline.signature.input, pipeline.signature.output)
            if isinstance(read, UsablePipeline):
                return read
            raise MusibotProblem(f"{name}@{version} cannot be used: it {read.reason}.")
    versions = [p.version for p in listing.pipelines if p.name == name]
    hint = (
        f" It has the versions {', '.join(versions)}."
        if versions
        else " See musibench musibot-pipelines."
    )
    raise MusibotProblem(f"Musibot at {musibot_url} has no pipeline {name}@{version}.{hint}")


@dataclass
class RunStatistics:
    """What a run did, for its summary."""

    samples: int = 0
    failed: int = 0
    retried: int = 0
    """Samples that took more than one attempt."""

    dropped_files: int = 0
    """Files outside the sample's own folder, at a subdivision level."""

    seconds: float = 0.0


def run_musibot_pipeline(
    folder: PredictionFolder,
    samples: list[GoldSample],
    pipeline: UsablePipeline,
    client: MusibotConnection,
    progress: Callable[[str], None] = print,
) -> RunStatistics:
    """Sends each sample to Musibot and writes what comes back into `pages/`.

    Raises `MusibotProblem` after an error that every sample would get, having
    kept the samples finished so far.
    """
    manifest = folder.manifest
    runner = manifest.runner
    assert isinstance(runner, MusibotRunner)

    from musibot.client import BatchJob

    def jobs() -> Iterator[Any]:
        # read lazily: the client asks for a job only when a page is free
        for sample in samples:
            prefix = pipeline.sample_prefix(sample.id)
            files = {
                prefix + name: (sample.folder / name).read_bytes() for name in pipeline.input_files
            }
            yield BatchJob(input=files, key=sample)

    def keep(file: Any) -> bool:
        return not pipeline.is_input(file.path)

    statistics = RunStatistics()
    start = time.monotonic()
    results = client.process_pages(
        jobs(),
        (runner.pipeline_name, runner.pipeline_version),
        keep,
        concurrency=runner.concurrency,
    )
    # closing the generator stops the workers and deletes the pages in flight
    with contextlib.closing(results):
        for result in results:
            sample: GoldSample = result.key
            if result.error is not None and is_fatal(result.error):
                raise MusibotProblem(
                    f"Musibot stopped the run on {sample.id}: {describe_error(result.error)}"
                )
            dropped, missing = collect_sample(folder, sample, pipeline, result.files)
            error = None
            if result.error is not None:
                error = describe_error(result.error)
            elif missing:
                error = f"the pipeline did not write {', '.join(missing)}"
            folder.write_execution(
                sample.id, Execution(seconds=round(result.seconds, 3), error=error)
            )

            statistics.samples += 1
            statistics.failed += error is not None
            statistics.retried += result.attempts > 1
            statistics.dropped_files += dropped
            line = f"[{statistics.samples}/{len(samples)}] {sample.id}"
            line += f" in {format_seconds(result.seconds)}"
            if result.attempts > 1:
                line += f" ({result.attempts} attempts)"
            if error is not None:
                line += f", failed: {(error.splitlines() or [''])[0]}"
            progress(line)
    statistics.seconds = time.monotonic() - start
    return statistics


def collect_sample(
    folder: PredictionFolder,
    sample: GoldSample,
    pipeline: UsablePipeline,
    files: dict[str, bytes],
) -> tuple[int, list[str]]:
    """Replaces the sample's folder with the files of its Musibot page.

    Returns how many files were dropped, being outside the sample's own folder,
    and the required outputs that are missing.
    """
    target = folder.sample_folder(sample.id)
    if target.exists():
        shutil.rmtree(target)
    target.mkdir(parents=True)

    prefix = pipeline.sample_prefix(sample.id)
    dropped = 0
    for path, data in files.items():
        relative = PurePosixPath(path[len(prefix) :]) if path.startswith(prefix) else None
        if relative is None or relative.is_absolute() or ".." in relative.parts:
            dropped += 1
            continue
        destination = target / Path(*relative.parts)
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(data)

    missing = [name for name in pipeline.output_files if not (target / name).is_file()]
    return dropped, missing


def declare_produced_outputs(
    folder: PredictionFolder, samples: list[GoldSample], pipeline: UsablePipeline
) -> tuple[PredictionFolder, list[str]]:
    """Adds to the manifest the optional outputs that at least one sample has.

    Returns the folder, read again if its manifest changed, and the outputs added.
    """
    manifest = folder.manifest
    added = [
        name
        for name in pipeline.optional_output_files
        if name not in manifest.output_files
        and any(folder.predicted_file(sample.id, name).is_file() for sample in samples)
    ]
    if not added:
        return folder, []
    updated: PredictionManifest = replace(manifest, output_files=(*manifest.output_files, *added))
    updated.save(folder.manifest_path)
    return PredictionFolder(folder.path), added
