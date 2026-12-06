"""Running a local model, the `cli` runner of `musibench predict`.

Implements docs/performing-prediction-with-local-models.md. The command gets
the sample folders appended, a batch at a time. Each sample folder is a
temporary folder holding copies of the sample's input files only, so the model
can neither read the gold it is predicting nor write into the dataset. After
the call has ended, everything the model wrote in a sample folder is moved
into `pages/`, so an interrupted run leaves no half-written sample there.

The command runs in a session of its own, so that a timeout or an interrupt
kills the whole process tree (an adapter script and the model it started)
rather than only the script, which would leave the model running and holding
the pipes open.
"""

import contextlib
import os
import shutil
import signal
import subprocess
import tempfile
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from ..samples import GoldSample
from .folder import Execution, PredictionFolder
from .manifest import CliRunner

ERROR_TAIL_LINES = 20
"""How many lines from the end of the error output go to `execution.json`."""

ERROR_TAIL_CHARACTERS = 4000
"""And at most how many characters, for a model that writes very long lines."""


@dataclass(frozen=True)
class CallResult:
    """How one call of the command ended."""

    returncode: int
    timed_out: bool
    seconds: float
    error_tail: str
    """The end of the error output, possibly empty."""

    def describe(self, timeout: float | None) -> str:
        """`exit code 1`, or `killed after 600 s (--timeout)`."""
        if self.timed_out:
            return f"killed after {format_seconds(timeout or self.seconds)} (--timeout)"
        return f"exit code {self.returncode}"


@dataclass
class RunStatistics:
    """What a run did, for its summary."""

    samples: int = 0
    calls: int = 0
    seconds: float = 0.0


def run_cli_model(
    folder: PredictionFolder,
    samples: list[GoldSample],
    runner: CliRunner,
    progress: Callable[[str], None] = print,
) -> RunStatistics:
    """Runs the command over the samples, a batch at a time, writing into `pages/`."""
    manifest = folder.manifest
    batches = [
        samples[start : start + runner.batch_size]
        for start in range(0, len(samples), runner.batch_size)
    ]
    statistics = RunStatistics()

    for number, batch in enumerate(batches, start=1):
        with tempfile.TemporaryDirectory(prefix="musibench-") as temporary:
            staged = stage_batch(Path(temporary), batch, folder, manifest.input_files)
            call = call_command(runner.command, [path for _, path in staged], runner.timeout)
            seconds_per_sample = call.seconds / len(batch)
            incomplete = 0
            for sample, path in staged:
                if not collect_sample(folder, sample, path, call, seconds_per_sample, runner):
                    incomplete += 1

        statistics.samples += len(batch)
        statistics.calls += 1
        statistics.seconds += call.seconds

        line = f"[{number}/{len(batches)}] {len(batch)} samples in {format_seconds(call.seconds)}"
        if call.timed_out or call.returncode != 0:
            line += f", {call.describe(runner.timeout)}"
        if incomplete:
            line += f", {incomplete} missing an output"
        progress(line)

    return statistics


def stage_batch(
    temporary: Path,
    batch: list[GoldSample],
    folder: PredictionFolder,
    input_files: tuple[str, ...],
) -> list[tuple[GoldSample, Path]]:
    """Creates a folder per sample, at its relative path, with copies of its inputs."""
    staged: list[tuple[GoldSample, Path]] = []
    for sample in batch:
        path = temporary / sample.id.relative_path(folder.level)
        path.mkdir(parents=True)
        for name in input_files:
            shutil.copyfile(sample.folder / name, path / name)
        staged.append((sample, path))
    return staged


def call_command(
    command: tuple[str, ...], sample_folders: list[Path], timeout: float | None
) -> CallResult:
    """Runs the command once with the sample folders appended, and waits for it."""
    start = time.monotonic()
    process = subprocess.Popen(
        [*command, *(str(path) for path in sample_folders)],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
        start_new_session=True,
    )
    timed_out = False
    try:
        _, error_output = process.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        timed_out = True
        kill_process_tree(process)
        _, error_output = process.communicate()
    except BaseException:
        # Ctrl+C reaches only musibench, because the command has its own session.
        kill_process_tree(process)
        process.wait()
        raise

    return CallResult(
        returncode=process.returncode,
        timed_out=timed_out,
        seconds=time.monotonic() - start,
        error_tail=tail(error_output.decode("utf-8", errors="replace")),
    )


def kill_process_tree(process: subprocess.Popen[bytes]) -> None:
    """Kills the command and everything it started."""
    if hasattr(os, "killpg"):
        with contextlib.suppress(ProcessLookupError):
            os.killpg(process.pid, signal.SIGKILL)
    else:
        process.kill()


def collect_sample(
    folder: PredictionFolder,
    sample: GoldSample,
    staged: Path,
    call: CallResult,
    seconds: float,
    runner: CliRunner,
) -> bool:
    """Moves what the model wrote into `pages/` and writes `execution.json`.

    The sample's folder in `pages/` is replaced as a whole, so that after a
    resumed run it holds the outputs of one call only, matching its
    `execution.json`. Returns whether the sample has every output.
    """
    manifest = folder.manifest
    target = folder.sample_folder(sample.id)
    if target.exists():
        shutil.rmtree(target)
    target.mkdir(parents=True)

    for entry in staged.iterdir():
        if entry.name in manifest.input_files and entry.is_file():
            continue
        shutil.move(entry, target / entry.name)

    missing = [name for name in manifest.output_files if not (target / name).is_file()]
    error = None
    if missing:
        error = f"{call.describe(runner.timeout)}, did not write {', '.join(missing)}"
        if call.error_tail:
            error += "\n" + call.error_tail
    folder.write_execution(sample.id, Execution(seconds=seconds, error=error))
    return not missing


def tail(text: str) -> str:
    """The last lines of the error output, which is where the error usually is."""
    lines = text.rstrip().splitlines()[-ERROR_TAIL_LINES:]
    return "\n".join(lines)[-ERROR_TAIL_CHARACTERS:]


def format_seconds(seconds: float) -> str:
    """`0.4 s`, `12 s`, `2 min`, `1 h 5 min`: roughly, for humans."""
    if seconds < 10:
        return f"{seconds:.1f} s"
    if seconds < 60:
        return f"{seconds:.0f} s"
    minutes = round(seconds / 60)
    if minutes < 60:
        return f"{minutes} min"
    return f"{minutes // 60} h {minutes % 60} min"
