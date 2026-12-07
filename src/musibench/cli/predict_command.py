"""`musibench predict`: run a model over a split, writing a prediction folder.

Two runners: `cli` runs a local command, which follows `--` and gets the
sample folders appended (docs/performing-prediction-with-local-models.md), and
`musibot` runs the Musibot pipeline named by `--pipeline`, whose signature
gives the level, inputs and outputs (docs/performing-prediction-with-musibot.md).
`--resume` continues an interrupted prediction from its manifest alone, so it
takes no other option.
"""

import argparse
import shutil
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any

from ..prediction.check import (
    CheckReport,
    PredictionUnusable,
    check_prediction,
    describe_split,
    plural,
)
from ..prediction.cli_runner import format_seconds, run_cli_model
from ..prediction.folder import PredictionFolder
from ..prediction.manifest import CliRunner, MusibotRunner, PredictionManifest
from ..samples import GoldSample, SelectionError, SubdivisionLevel, select_samples
from ..version import package_version
from ..workspace import Dataset, DatasetNotFound, Workspace

if TYPE_CHECKING:
    from ..prediction.signatures import UsablePipeline

NAME = "predict"

DESCRIPTION = "Run a model over a dataset split and write its outputs into a prediction folder"

DEFAULT_INPUT = "image.jpg"

DEFAULT_BATCH_SIZE = 32

DEFAULT_CONCURRENCY = 4

# manifest fields as the user gives them on the command line
OPTION_OF_FIELD = {
    "model.name": "--model",
    "model.command": "the command after --",
    "model.batch_size": "--batch-size",
    "model.timeout": "--timeout",
    "model.pipeline": "--pipeline",
    "model.concurrency": "--concurrency",
    "split.splits_file": "--splits-file",
    "split.name": "--split",
    "input_files": "--input",
    "output_files": "--output",
}


def define_parser(parser: argparse.ArgumentParser) -> None:
    parser.usage = (
        "musibench predict --model NAME --dataset NAME --level LEVEL --output FILE "
        "[options] -- COMMAND [ARGS ...]\n"
        "       musibench predict --pipeline NAME@VERSION --dataset NAME [options]\n"
        "       musibench predict --resume PREDICTION"
    )
    parser.add_argument(
        "--pipeline",
        metavar="NAME@VERSION",
        help="Run this Musibot pipeline or model, e.g. mzk-page@2, instead of a local command",
    )
    parser.add_argument(
        "--model",
        help="Name of the model including its version, e.g. zeus-ayce-2026-08-03. "
        "Path-safe: letters, digits, -, _ and . (default for --pipeline: NAME-VERSION)",
    )
    parser.add_argument("--dataset", help="Folder name of the dataset in datasets/")
    parser.add_argument("--split", default="test", help="Split to predict (default: test)")
    parser.add_argument(
        "--splits-file",
        default="splits.json",
        help="Splits file in the dataset root (default: splits.json)",
    )
    parser.add_argument(
        "--level",
        choices=[level.value for level in SubdivisionLevel],
        help="The subdivision level of the samples",
    )
    parser.add_argument(
        "--input",
        action="append",
        metavar="FILE",
        help=f"Gold file copied into each sample folder. Repeatable. Default: {DEFAULT_INPUT}",
    )
    parser.add_argument(
        "--output",
        action="append",
        metavar="FILE",
        help="File the model is expected to produce in each sample folder. Repeatable.",
    )
    parser.add_argument(
        "--batch-size",
        type=int,
        help=f"Number of sample folders per call of the command (default: {DEFAULT_BATCH_SIZE})",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        help="Seconds after which a call is killed (default: no limit)",
    )
    parser.add_argument(
        "--concurrency",
        type=int,
        help="With --pipeline: how many samples are processed by Musibot at once "
        f"(default: {DEFAULT_CONCURRENCY})",
    )
    parser.add_argument(
        "--resume",
        type=Path,
        metavar="PREDICTION",
        help="Continue an interrupted prediction: run the command again only for the "
        "samples still missing an output",
    )
    parser.add_argument(
        "model_command",
        nargs="*",
        metavar="COMMAND",
        help="The command that runs the model, after --. The sample folders are appended to it.",
    )


def execute(parser: argparse.ArgumentParser, args: argparse.Namespace) -> None:
    from ..prediction.musibot_runner import MusibotProblem

    try:
        if args.resume is not None:
            resume(parser, args)
        elif args.pipeline is not None:
            predict_with_musibot(args)
        else:
            predict(parser, args)
    except PredictionUnusable as error:
        for problem in error.problems:
            print(problem, file=sys.stderr)
        sys.exit(1)
    except MusibotProblem as problem:
        print(problem, file=sys.stderr)
        sys.exit(1)


def refuse(given: list[tuple[str, Any]], reason: str) -> None:
    """A usage error naming the options that were given but do not apply."""
    named = [option for option, value in given if value]
    if named:
        usage_error(f"{reason}, not {', '.join(named)}")


def predict(parser: argparse.ArgumentParser, args: argparse.Namespace) -> None:
    missing = [
        option
        for option, value in [
            ("--model", args.model),
            ("--dataset", args.dataset),
            ("--level", args.level),
            ("--output", args.output),
            ("the command after --", args.model_command),
        ]
        if not value
    ]
    if missing:
        usage_error(f"a new prediction needs {', '.join(missing)}")
    refuse([("--concurrency", args.concurrency)], "a local command takes --batch-size")

    workspace = Workspace.current()
    dataset = find_dataset(workspace, args.dataset)
    manifest = new_manifest(
        PredictionManifest(
            musibench_version=package_version(),
            model_name=args.model,
            runner=CliRunner(
                command=tuple(args.model_command),
                batch_size=DEFAULT_BATCH_SIZE if args.batch_size is None else args.batch_size,
                timeout=args.timeout,
            ),
            dataset_name=dataset.name,
            dataset_version=dataset.manifest.dataset_version,
            splits_file=args.splits_file,
            split=args.split,
            subdivision_level=SubdivisionLevel(args.level),
            input_files=tuple(args.input or [DEFAULT_INPUT]),
            output_files=tuple(args.output),
            created_at=datetime.now(UTC).replace(microsecond=0),
        )
    )
    assert isinstance(manifest.runner, CliRunner)
    samples = select(dataset, manifest)
    check_command_runs(manifest.runner.command)

    folder = create_folder(workspace, manifest)
    run(folder, samples, workspace)


def predict_with_musibot(args: argparse.Namespace) -> None:
    from ..prediction import musibot_runner

    name, at, version = args.pipeline.partition("@")
    if not (name and at and version):
        usage_error(f"--pipeline takes NAME@VERSION, e.g. mzk-page@2, not {args.pipeline}")
    if not args.dataset:
        usage_error("a new prediction needs --dataset")
    refuse(
        [
            ("--level", args.level),
            ("--input", args.input),
            ("--output", args.output),
            ("--batch-size", args.batch_size),
            ("--timeout", args.timeout),
            ("a command", args.model_command),
        ],
        "--pipeline takes the level, inputs and outputs from the pipeline's signature",
    )

    workspace = Workspace.current()
    dataset = find_dataset(workspace, args.dataset)
    url, token = musibot_runner.settings(workspace)
    with musibot_runner.connect(url, token) as client:
        pipeline = musibot_runner.find_pipeline(client, url, name, version)
        manifest = new_manifest(
            PredictionManifest(
                musibench_version=package_version(),
                model_name=args.model or f"{name}-{version}",
                runner=MusibotRunner(
                    pipeline_name=name,
                    pipeline_version=version,
                    musibot_url=url,
                    concurrency=(
                        DEFAULT_CONCURRENCY if args.concurrency is None else args.concurrency
                    ),
                ),
                dataset_name=dataset.name,
                dataset_version=dataset.manifest.dataset_version,
                splits_file=args.splits_file,
                split=args.split,
                subdivision_level=pipeline.level,
                input_files=pipeline.input_files,
                output_files=pipeline.output_files,
                created_at=datetime.now(UTC).replace(microsecond=0),
            )
        )
        samples = select(dataset, manifest)
        folder = create_folder(workspace, manifest)
        run_musibot(folder, samples, samples, pipeline, client, workspace)


def find_dataset(workspace: Workspace, name: str) -> Dataset:
    try:
        return workspace.dataset(name)
    except DatasetNotFound as error:
        raise PredictionUnusable([str(error)]) from error


def new_manifest(manifest: PredictionManifest) -> PredictionManifest:
    """The manifest of a new prediction, or a usage error naming the options at fault."""
    manifest_json = manifest.to_json()
    problems = PredictionManifest.validate(manifest_json)
    if problems:
        usage_error(
            "; ".join(
                f"{OPTION_OF_FIELD.get(problem.field or '', problem.field)}: {problem.message}"
                for problem in problems
            )
        )
    return PredictionManifest.from_json(manifest_json)


def select(dataset: Dataset, manifest: PredictionManifest) -> list[GoldSample]:
    """The samples to predict, or `PredictionUnusable` if there are none."""
    try:
        selection = select_samples(
            dataset,
            manifest.splits_file,
            manifest.split,
            manifest.subdivision_level,
            list(manifest.input_files),
        )
    except SelectionError as error:
        raise PredictionUnusable([str(error)]) from error
    if not selection.samples:
        raise PredictionUnusable(
            [
                f"The {manifest.split} split of {dataset.name} has no samples at the "
                f"{manifest.subdivision_level} level with the input files "
                f"({', '.join(manifest.input_files)}), so there is nothing to predict."
            ]
        )
    return selection.samples


def create_folder(workspace: Workspace, manifest: PredictionManifest) -> PredictionFolder:
    created = PredictionFolder.create(workspace.predictions, manifest)
    folder = PredictionFolder(created.path.relative_to(workspace.root))
    print(f"Prediction: {folder.path}")
    return folder


def resume(parser: argparse.ArgumentParser, args: argparse.Namespace) -> None:
    refuse(
        [
            ("--model", args.model),
            ("--dataset", args.dataset),
            ("--level", args.level),
            ("--input", args.input),
            ("--output", args.output),
            ("--timeout", args.timeout),
            ("--batch-size", args.batch_size),
            ("--pipeline", args.pipeline),
            ("--concurrency", args.concurrency),
            ("a command", args.model_command),
        ],
        "--resume takes everything from the prediction's manifest",
    )

    workspace = Workspace.current()
    folder = PredictionFolder(args.resume)
    report = check_prediction(folder, workspace)
    runner = report.manifest.runner
    if isinstance(runner, MusibotRunner):
        resume_with_musibot(folder, report, runner, workspace)
        return
    if not isinstance(runner, CliRunner):
        raise PredictionUnusable(
            [f"The prediction was made by the {runner.NAME} runner, which cannot be resumed."]
        )

    incomplete = set(report.incomplete())
    samples = [sample for sample in report.selection.samples if sample.id in incomplete]
    if not samples:
        print(f"Nothing to resume: every sample of {report.describe()} is complete.")
        return

    check_command_runs(runner.command)
    print(f"Resuming {len(samples)} of {len(report.selection.samples)} samples in {folder.path}")
    run(folder, samples, workspace)


def resume_with_musibot(
    folder: PredictionFolder, report: CheckReport, runner: MusibotRunner, workspace: Workspace
) -> None:
    """Sends again the samples missing a required output, to the recorded deployment."""
    from ..prediction import musibot_runner

    url, token = musibot_runner.settings(workspace)
    if url.rstrip("/") != runner.musibot_url.rstrip("/"):
        print(f"Resuming on {runner.musibot_url}, where the prediction was made, not on {url}.")
    manifest = report.manifest
    name = f"{runner.pipeline_name}@{runner.pipeline_version}"
    with musibot_runner.connect(runner.musibot_url, token) as client:
        pipeline = musibot_runner.find_pipeline(
            client, runner.musibot_url, runner.pipeline_name, runner.pipeline_version
        )
        if pipeline.level != manifest.subdivision_level or pipeline.input_files != tuple(
            manifest.input_files
        ):
            raise PredictionUnusable(
                [
                    f"The signature of {name} changed since the prediction was made: it now "
                    f"reads {', '.join(pipeline.input_files)} at the {pipeline.level} level."
                ]
            )
        samples = [
            sample
            for sample in report.selection.samples
            if not set(pipeline.output_files) <= set(report.outputs.get(sample.id, []))
        ]
        if not samples:
            print(f"Nothing to resume: every sample of {report.describe()} is complete.")
            return
        print(
            f"Resuming {len(samples)} of {len(report.selection.samples)} samples in {folder.path}"
        )
        run_musibot(folder, samples, report.selection.samples, pipeline, client, workspace)


def check_command_runs(command: tuple[str, ...]) -> None:
    """Refuses a command that cannot be started, before any folder is created or changed."""

    if shutil.which(command[0]) is None:
        hint = " (is it executable? chmod +x)" if Path(command[0]).is_file() else ""
        raise PredictionUnusable([f"Cannot run {command[0]}: no such executable{hint}."])


def run(folder: PredictionFolder, samples: list[GoldSample], workspace: Workspace) -> None:
    """Runs the model, then prints the summary of the whole prediction folder."""

    manifest = folder.manifest
    assert isinstance(manifest.runner, CliRunner)
    try:
        statistics = run_cli_model(folder, samples, manifest.runner)
    except KeyboardInterrupt:
        print(
            "\nInterrupted. The samples finished so far are kept. To continue, run:\n"
            f"  musibench predict --resume {folder.path}",
            file=sys.stderr,
        )
        sys.exit(130)

    report = check_prediction(folder, workspace)
    print()
    print(
        f"Predicted {plural(statistics.samples, 'sample')} of {manifest.dataset_name} "
        f"({describe_split(manifest)}) in {plural(statistics.calls, 'call')}, "
        f"{format_seconds(statistics.seconds)}"
    )
    print("\n".join(report.summary_lines()))
    for line in report.warning_lines():
        print(line)


def run_musibot(
    folder: PredictionFolder,
    samples: list[GoldSample],
    selected: list[GoldSample],
    pipeline: "UsablePipeline",
    client: Any,
    workspace: Workspace,
) -> None:
    """Runs the pipeline over `samples`, declares the optional outputs some of `selected`
    have, then prints the summary of the whole prediction folder."""
    from ..prediction.musibot_runner import (
        MusibotProblem,
        declare_produced_outputs,
        run_musibot_pipeline,
    )

    resume_hint = f"To continue, run:\n  musibench predict --resume {folder.path}"
    try:
        statistics = run_musibot_pipeline(folder, samples, pipeline, client)
    except KeyboardInterrupt:
        declare_produced_outputs(folder, selected, pipeline)
        print(
            f"\nInterrupted. The samples finished so far are kept. {resume_hint}", file=sys.stderr
        )
        sys.exit(130)
    except MusibotProblem as problem:
        declare_produced_outputs(folder, selected, pipeline)
        print(f"{problem}\nThe samples finished so far are kept. {resume_hint}", file=sys.stderr)
        sys.exit(1)

    folder, added = declare_produced_outputs(folder, selected, pipeline)
    manifest = folder.manifest
    assert isinstance(manifest.runner, MusibotRunner)
    report = check_prediction(folder, workspace)
    print()
    print(
        f"Predicted {plural(statistics.samples, 'sample')} of {manifest.dataset_name} "
        f"({describe_split(manifest)}) with {manifest.runner.pipeline_name}@"
        f"{manifest.runner.pipeline_version} in {format_seconds(statistics.seconds)}"
    )
    print("\n".join(report.summary_lines()))
    if added:
        print(f"Declared the optional {', '.join(added)}, which some samples have.")
    if statistics.retried:
        print(f"{plural(statistics.retried, 'sample')} needed more than one attempt.")
    if statistics.dropped_files:
        print(
            f"Dropped {plural(statistics.dropped_files, 'file')} the pipeline wrote outside "
            "the sample's own folder (see docs/musibot-signatures.md)."
        )
    for line in report.warning_lines():
        print(line)


def usage_error(message: str) -> None:
    """Exits like argparse does on a usage error, naming this command."""
    print(f"musibench predict: error: {message}", file=sys.stderr)
    print("See musibench predict --help.", file=sys.stderr)
    sys.exit(2)
