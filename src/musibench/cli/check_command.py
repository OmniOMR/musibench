"""`musibench check`: is a prediction folder ready to be evaluated?

Mostly for predictions made outside Musibench, whose manifest was written by
hand (docs/performing-prediction-with-local-models.md#predictions-produced-without-musibench).
Exits with 1 when the folder cannot be evaluated. Missing outputs and the
warnings do not change the exit code: a missing output is the model's failure,
which evaluation counts, not a problem of the folder.
"""

import argparse
import sys
from pathlib import Path

NAME = "check"

DESCRIPTION = "Check that a prediction folder can be evaluated, without computing any metric"


def define_parser(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "prediction",
        type=Path,
        help="The prediction folder, e.g. predictions/my-own-prediction",
    )


def execute(parser: argparse.ArgumentParser, args: argparse.Namespace) -> None:
    from ..prediction.check import PredictionUnusable, check_prediction
    from ..prediction.folder import PredictionFolder
    from ..workspace import Workspace

    folder = PredictionFolder(Path(args.prediction))
    try:
        report = check_prediction(folder, Workspace.current())
    except PredictionUnusable as error:
        print(f"The prediction {folder.path} cannot be evaluated:", file=sys.stderr)
        for problem in error.problems:
            print(f"  {problem}", file=sys.stderr)
        sys.exit(1)

    print(f"Checked {report.manifest.model_name} on {report.describe()}")
    if report.selection.samples:
        print("\n".join(report.summary_lines()))

    if report.warnings:
        print()
        print("Warnings:")
        for warning in report.warnings:
            print(f"  - {warning}")
