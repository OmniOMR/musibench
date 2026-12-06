"""`musibench predict`: run a model over a split, writing a prediction folder.

Only the `cli` runner exists so far (docs/performing-prediction-with-local-models.md):
the command follows `--`, and Musibench appends the sample folders to it.
`--resume` continues an interrupted prediction from its manifest alone, so it
takes no other option.
"""

import argparse
import shutil
import sys
from datetime import UTC, datetime
from pathlib import Path

from ..prediction.check import PredictionUnusable, check_prediction, describe_split, plural
from ..prediction.cli_runner import format_seconds, run_cli_model
from ..prediction.folder import PredictionFolder
from ..prediction.manifest import CliRunner, PredictionManifest
from ..samples import GoldSample, SelectionError, SubdivisionLevel, select_samples
from ..version import package_version
from ..workspace import DatasetNotFound, Workspace

NAME = "predict"

DESCRIPTION = "Run a model over a dataset split and write its outputs into a prediction folder"

DEFAULT_INPUT = "image.jpg"

# manifest fields as the user gives them on the command line
OPTION_OF_FIELD = {
    "model.name": "--model",
    "model.command": "the command after --",
    "model.batch_size": "--batch-size",
    "model.timeout": "--timeout",
    "split.splits_file": "--splits-file",
    "split.name": "--split",
    "input_files": "--input",
    "output_files": "--output",
}


def define_parser(parser: argparse.ArgumentParser) -> None:
    parser.usage = (
        "musibench predict --model NAME --dataset NAME --level LEVEL --output FILE "
        "[options] -- COMMAND [ARGS ...]\n"
        "       musibench predict --resume PREDICTION"
    )
    parser.add_argument(
        "--model",
        help="Name of the model including its version, e.g. zeus-ayce-2026-08-03. "
        "Path-safe: letters, digits, -, _ and .",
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
        default=32,
        help="Number of sample folders per call of the command (default: 32)",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        help="Seconds after which a call is killed (default: no limit)",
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
    try:
        if args.resume is not None:
            resume(parser, args)
        else:
            predict(parser, args)
    except PredictionUnusable as error:
        for problem in error.problems:
            print(problem, file=sys.stderr)
        sys.exit(1)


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

    workspace = Workspace.current()
    try:
        dataset = workspace.dataset(args.dataset)
    except DatasetNotFound as error:
        raise PredictionUnusable([str(error)]) from error

    manifest_json = PredictionManifest(
        musibench_version=package_version(),
        model_name=args.model,
        runner=CliRunner(
            command=tuple(args.model_command), batch_size=args.batch_size, timeout=args.timeout
        ),
        dataset_name=dataset.name,
        dataset_version=dataset.manifest.dataset_version,
        splits_file=args.splits_file,
        split=args.split,
        subdivision_level=SubdivisionLevel(args.level),
        input_files=tuple(args.input or [DEFAULT_INPUT]),
        output_files=tuple(args.output),
        created_at=datetime.now(UTC).replace(microsecond=0),
    ).to_json()
    problems = PredictionManifest.validate(manifest_json)
    if problems:
        usage_error(
            "; ".join(
                f"{OPTION_OF_FIELD.get(problem.field or '', problem.field)}: {problem.message}"
                for problem in problems
            )
        )
    manifest = PredictionManifest.from_json(manifest_json)
    assert isinstance(manifest.runner, CliRunner)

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

    check_command_runs(manifest.runner.command)

    created = PredictionFolder.create(workspace.predictions, manifest)
    folder = PredictionFolder(created.path.relative_to(workspace.root))
    print(f"Prediction: {folder.path}")
    run(folder, selection.samples, workspace)


def resume(parser: argparse.ArgumentParser, args: argparse.Namespace) -> None:
    given = [
        option
        for option, value in [
            ("--model", args.model),
            ("--dataset", args.dataset),
            ("--level", args.level),
            ("--input", args.input),
            ("--output", args.output),
            ("--timeout", args.timeout),
            ("a command", args.model_command),
        ]
        if value
    ]
    if given:
        usage_error(
            f"--resume takes everything from the prediction's manifest, not {', '.join(given)}"
        )

    workspace = Workspace.current()
    folder = PredictionFolder(args.resume)
    report = check_prediction(folder, workspace)
    runner = report.manifest.runner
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


def usage_error(message: str) -> None:
    """Exits like argparse does on a usage error, naming this command."""
    print(f"musibench predict: error: {message}", file=sys.stderr)
    print("See musibench predict --help.", file=sys.stderr)
    sys.exit(2)
