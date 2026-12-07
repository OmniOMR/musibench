"""`musibench musibot-pipelines`: what the Musibot deployment offers, read by its signatures.

See docs/performing-prediction-with-musibot.md and docs/musibot-signatures.md.
"""

import argparse
import sys

NAME = "musibot-pipelines"

DESCRIPTION = "List the pipelines of the Musibot deployment and how they can be used"


def define_parser(parser: argparse.ArgumentParser) -> None:
    pass


def execute(parser: argparse.ArgumentParser, args: argparse.Namespace) -> None:
    from ..prediction import musibot_runner
    from ..prediction.musibot_runner import MusibotProblem
    from ..workspace import Workspace

    try:
        url, token = musibot_runner.settings(Workspace.current())
        with musibot_runner.connect(url, token) as client:
            listing = musibot_runner.list_pipelines(client, url)
    except MusibotProblem as problem:
        print(problem, file=sys.stderr)
        sys.exit(1)
    print(f"Pipelines at {url}")
    print()
    print("\n".join(format_listing(listing)))


def format_listing(listing: object) -> list[str]:
    """One line per pipeline: level, inputs and outputs, or why it is not usable."""
    from ..prediction.signatures import UsablePipeline, read_signature

    pipelines = getattr(listing, "pipelines", [])
    if not pipelines:
        return ["The deployment offers no pipelines at the moment."]
    rows: list[tuple[str, ...]] = []
    for pipeline in pipelines:
        name = f"{pipeline.name}@{pipeline.version}"
        read = read_signature(pipeline.signature.input, pipeline.signature.output)
        if isinstance(read, UsablePipeline):
            row: tuple[str, ...] = (
                name,
                read.level.value,
                ", ".join(read.input_files),
                read.describe_outputs(),
            )
        else:
            row = (name, f"not usable: {read.reason}")
        if pipeline.instances == 0:
            row = (*row[:-1], row[-1] + "   (nothing runs it at the moment)")
        rows.append(row)

    header = ("PIPELINE", "LEVEL", "INPUT", "OUTPUTS")
    usable = [row for row in rows if len(row) == len(header)]
    widths = [max(len(row[column]) for row in [header, *usable]) for column in range(3)]
    lines = []
    for row in [header, *rows]:
        if len(row) == len(header):
            cells = [cell.ljust(width) for cell, width in zip(row[:3], widths, strict=True)]
            lines.append("  ".join([*cells, row[3]]))
        else:
            lines.append(f"{row[0].ljust(widths[0])}  {row[1]}")
    lines.extend(f"Warning: {warning.message}" for warning in getattr(listing, "warnings", []))
    return lines
