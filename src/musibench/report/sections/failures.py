"""Failures: every sample whose predicted file is missing or cannot be parsed, per file."""

from ...samples import SubdivisionLevel
from ..common import format_percent, page_anchor, sample_anchor, sample_label, section
from ..data import ReportData
from ..html import Html, el

ERROR_LINES = 3
ERROR_CHARACTERS = 400


def render(data: ReportData) -> Html:
    if not data.failures:
        return Html("")
    parts = []
    for binding in data.failures:
        split = binding.split
        failed = sorted(
            (result for result in binding.samples.values() if result.status == "failed"),
            key=lambda result: result.sample,
        )
        title = (
            f"{binding.record.predicted_file} — {len(failed)} failed of {split['samples']} "
            f"({format_percent(split['values']['rate'])})"
        )
        parts.append(el("h3", title))
        if not failed:
            continue
        rows = []
        for result in failed:
            target = (
                page_anchor(result.sample.page)
                if data.level == SubdivisionLevel.PAGE
                else sample_anchor(result.sample)
            )
            execution = f"../pages/{result.sample.relative_path(data.level)}/execution.json"
            rows.append(
                el(
                    "tr",
                    el(
                        "td",
                        sample_label(data, result.sample, to_row=True),
                        " ",
                        el("a", "↑", href=f"#{target}", title="the sample's row"),
                    ),
                    el("td", result.reason),
                    el(
                        "td",
                        error_lines(result.error),
                        " ",
                        el("a", "execution.json", href=execution, class_="small"),
                    ),
                )
            )
        parts.append(
            el(
                "table",
                el("thead", el("tr", el("th", "sample"), el("th", "reason"), el("th", "error"))),
                el("tbody", rows),
                class_="failures",
            )
        )
    return section("failures", "Failures", parts)


def error_lines(error: object) -> Html:
    """The execution error first, then each metric's, each cut to a few lines."""
    if not error:
        return Html("")
    entries = list(error.items()) if isinstance(error, dict) else [("", error)]
    lines = []
    for source, message in entries:
        text = shorten(str(message))
        lines.append(el("div", el("b", f"{source}: ") if source else "", el("pre", text)))
    return el("div", lines, class_="errors")


def shorten(text: str) -> str:
    """At most 3 lines and 400 characters; the full text is in `execution.json`."""
    lines = text.strip().splitlines()
    shortened = "\n".join(lines[:ERROR_LINES])
    if len(shortened) > ERROR_CHARACTERS:
        shortened = shortened[:ERROR_CHARACTERS].rstrip()
    if shortened != "\n".join(lines):
        shortened += " …"
    return shortened
