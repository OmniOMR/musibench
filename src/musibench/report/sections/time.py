"""Time: the *time* values in detail, and the slowest samples when samples were timed alone."""

import statistics

from ...prediction.check import plural
from ...prediction.cli_runner import format_seconds
from ...prediction.manifest import CliRunner
from ..common import FAIL, section
from ..common import sample_label as label
from ..data import ReportData
from ..html import Html, el

SLOWEST = 10


def render(data: ReportData) -> Html:
    if data.time is None:
        return Html("")
    timed = {
        sample: execution.seconds
        for sample, execution in data.executions.items()
        if execution is not None and execution.seconds is not None
    }
    coverage = f"timed {len(timed)} of {plural(len(data.samples), 'sample')}"
    if not timed:
        return section("time", "Time", el("p", f"No time was recorded: {coverage}."))

    total = sum(timed.values())
    line = (
        f"total {format_seconds(total)}   mean {format_seconds(total / len(timed))} per sample   "
        f"median {format_seconds(statistics.median(timed.values()))}   {coverage}"
    )
    parts = [el("p", line)]
    runner = data.manifest.runner
    if isinstance(runner, CliRunner) and runner.batch_size > 1:
        parts.append(
            el(
                "p",
                f"runner cli, batch size {runner.batch_size}: every sample of a call has the same "
                "time, so the slowest samples are not listed.",
                class_="note",
            )
        )
    else:
        slowest = sorted(timed.items(), key=lambda item: (-item[1], item[0]))[:SLOWEST]
        rows = [
            el(
                "tr",
                el("td", label(data, sample, to_row=True)),
                el("td", format_seconds(seconds), class_="number"),
                el("td", FAIL if data.failed_files(sample) else "", class_="fail"),
            )
            for sample, seconds in slowest
        ]
        parts += [el("h3", "slowest samples"), el("table", el("tbody", rows))]
    parts.append(
        el(
            "p",
            "The time of a call is split evenly among its samples. Timing is only comparable "
            "between predictions made on the same hardware; for Musibot it includes network and "
            "queuing overhead.",
            class_="note",
        )
    )
    return section("time", "Time", parts)
