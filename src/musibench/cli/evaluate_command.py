"""`musibench evaluate`: compute the metrics of a prediction into its `metrics/` folder.

See docs/evaluating-a-prediction.md. Evaluation is incremental: what is up to
date is not computed again, and an interrupted evaluation continues where it
stopped. The metric libraries are imported only by `execute` (and by the
workers that compute the samples).
"""

import argparse
import os
import sys
from pathlib import Path

NAME = "evaluate"

DESCRIPTION = "Compute the metrics of a prediction"


def define_parser(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("prediction", type=Path, help="The prediction folder")
    parser.add_argument(
        "--metric",
        action="append",
        metavar="METRIC",
        help="Metric to compute, as metric, metric:gold-file or "
        "metric:gold-file:predicted-file. Repeatable. Default: all metrics that apply, "
        "except those computed only on request (tedn). See musibench metrics.",
    )
    parser.add_argument(
        "--recompute",
        action="store_true",
        help="Compute everything again, even what is already up to date",
    )
    parser.add_argument(
        "--jobs",
        type=int,
        default=os.cpu_count() or 1,
        help="How many samples are evaluated in parallel (default: the number of CPU cores)",
    )


def execute(parser: argparse.ArgumentParser, args: argparse.Namespace) -> None:
    from ..evaluation.bindings import BindingError
    from ..evaluation.console import plan_lines, summary_lines
    from ..evaluation.evaluate import Evaluation, evaluate
    from ..evaluation.run import MetricBug
    from ..prediction.check import PredictionUnusable
    from ..prediction.folder import PredictionFolder
    from ..workspace import Workspace

    folder = PredictionFolder(Path(args.prediction))
    if args.jobs < 1:
        print("musibench evaluate: error: --jobs must be at least 1", file=sys.stderr)
        sys.exit(2)

    def announce(evaluation: Evaluation) -> None:
        print(f"Evaluating {folder.path}")
        for line in plan_lines(evaluation):
            print(line)

    show_progress = sys.stderr.isatty()

    def progress(finished: int, total: int) -> None:
        if show_progress and total:
            end = "\n" if finished == total else ""
            print(f"\r  {finished} of {total} computed", end=end, file=sys.stderr, flush=True)

    try:
        evaluation = evaluate(
            folder,
            Workspace.current(),
            args.metric,
            args.recompute,
            args.jobs,
            announce=announce,
            progress=progress,
        )
    except PredictionUnusable as error:
        print(f"The prediction {folder.path} cannot be evaluated:", file=sys.stderr)
        for problem in error.problems:
            print(f"  {problem}", file=sys.stderr)
        sys.exit(1)
    except BindingError as error:
        print(f"musibench evaluate: error: {error}", file=sys.stderr)
        sys.exit(2)
    except MetricBug as error:
        print(f"\n{error}", file=sys.stderr)
        sys.exit(1)
    except KeyboardInterrupt:
        print(
            "\nInterrupted. The samples computed so far are kept: "
            "run musibench evaluate again to continue.",
            file=sys.stderr,
        )
        sys.exit(130)

    print()
    for line in summary_lines(folder, evaluation):
        print(line)
    for line in evaluation.report.warning_lines():
        print(line)

    from ..report.build import build_report

    order = [binding.folder_name for binding in evaluation.bindings]
    report = build_report(folder, Workspace.current(), order)
    print()
    print(f"Report: {shown(report.html)}")
    if report.pdf is not None:
        print(f"        {shown(report.pdf)}")
    for note in report.notes:
        print(f"  - {note}")


def shown(path: Path) -> str:
    """A path relative to the working directory, where it is inside it."""
    try:
        return str(path.resolve().relative_to(Path.cwd().resolve()))
    except ValueError:
        return str(path)
