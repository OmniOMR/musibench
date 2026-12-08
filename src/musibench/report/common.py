"""What the sections share: number formats, the order of rows, cells and links.

The rules are those of the Conventions in docs/report-structure.md.
"""

import math
from collections.abc import Callable, Sequence
from typing import Any

from ..metrics.base import ValueSpec
from ..prediction.cli_runner import format_seconds
from ..samples import SampleId, Score, SubdivisionLevel
from .data import Column, ReportData
from .html import Html, el

FAIL = "FAIL"
NO_VALUE = "—"

ROW_LIMIT = 300
"""Above this many rows, a table shows the worst, the median and the best 100."""

KEPT_ROWS = 100


# === numbers ===


def format_value(spec: ValueSpec, value: float | None, unit: bool = False) -> str:
    """A fraction as a percentage with two decimals (`14.21`), seconds as `7.2 s`."""
    if value is None:
        return NO_VALUE
    if spec.unit == "fraction":
        return f"{100 * value:.2f}" + (" %" if unit else "")
    if spec.unit == "seconds":
        return format_seconds(value)
    return f"{value:g}"


def format_percent(value: float | None) -> str:
    return NO_VALUE if value is None else f"{100 * value:.2f} %"


# === order ===


def worst_first_key(
    value: float | None, size: float | None, sample: SampleId | str, better: str
) -> tuple[Any, ...]:
    """Worst value first, then the larger sample, then the ID; no value last."""
    if value is None:
        return (1, 0.0, 0.0, str(sample))
    badness = value if better == "lower" else -value
    return (0, -badness, -(size or 0.0), str(sample))


def sample_rows(data: ReportData) -> list[SampleId]:
    """All samples, worst first by the primary value."""
    primary = data.primary
    samples = [sample.id for sample in data.samples]
    if primary is None:
        return samples

    def key(sample: SampleId) -> tuple[Any, ...]:
        result = primary.binding.samples.get(sample)
        value = None if result is None else result.values.get(primary.spec.name)
        size = None if result is None else result.size
        return worst_first_key(value, size, sample, primary.spec.better)

    return sorted(samples, key=key)


def page_rows(data: ReportData) -> list[str]:
    """All pages with samples, worst first by the primary value."""
    pages = sorted({sample.id.page for sample in data.samples})
    primary = data.primary
    if primary is None:
        return pages
    aggregated = primary.binding.pages

    def key(page: str) -> tuple[Any, ...]:
        entry = aggregated.get(page)
        value = None if entry is None else entry["values"].get(primary.spec.name)
        size = None
        if entry is not None and entry["state"] is not None and primary.binding.metric:
            size = primary.binding.metric.size(entry["state"])
        return worst_first_key(value, size, page, primary.spec.better)

    return sorted(pages, key=key)


def score_rows(data: ReportData) -> list[Score]:
    """All scores with samples, worst first by the primary value."""
    scores = list(data.scores)
    primary = data.primary
    if primary is None:
        return scores
    aggregated = primary.binding.scores

    def key(score: Score) -> tuple[Any, ...]:
        entry = aggregated.get(score)
        value = None if entry is None else entry["values"].get(primary.spec.name)
        size = None
        if entry is not None and entry["state"] is not None and primary.binding.metric:
            size = primary.binding.metric.size(entry["state"])
        return worst_first_key(value, size, score_name(score), primary.spec.better)

    return sorted(scores, key=key)


def limit_rows[T](rows: Sequence[T], noun: str) -> list[tuple[T, None] | tuple[None, str]]:
    """The rows to show, with a `… 412 pages left out …` row where some are left out."""
    if len(rows) <= ROW_LIMIT:
        return [(row, None) for row in rows]
    middle = len(rows) // 2 - KEPT_ROWS // 2
    kept = [
        range(0, KEPT_ROWS),
        range(middle, middle + KEPT_ROWS),
        range(len(rows) - KEPT_ROWS, len(rows)),
    ]
    shown: list[tuple[T, None] | tuple[None, str]] = []
    previous_end = 0
    for block in kept:
        if block.start > previous_end:
            shown.append((None, f"… {block.start - previous_end} {noun} left out …"))
        shown.extend((rows[index], None) for index in block)
        previous_end = block.stop
    return shown


# === cells ===


def sample_cell(column: Column, sample: SampleId) -> tuple[str, str]:
    """The text of a sample's cell and its CSS class: `FAIL`, `—` or the value."""
    result = column.binding.samples.get(sample)
    if result is None or result.status == "skipped":
        return NO_VALUE, "none"
    if result.status == "failed":
        return FAIL, "fail"
    return format_value(column.spec, result.values.get(column.spec.name)), "number"


def page_cell(column: Column, page: str) -> tuple[str, str]:
    """A page shows `FAIL` only if all of its samples failed."""
    return group_cell(column, column.binding.pages.get(page))


def score_cell(column: Column, score: Score) -> tuple[str, str]:
    """A score shows `FAIL` only if all of its samples failed."""
    return group_cell(column, column.binding.scores.get(score))


def group_cell(column: Column, entry: dict[str, Any] | None) -> tuple[str, str]:
    """The cell of a group of samples in `aggregates.json`: `—`, `FAIL` or its value."""
    if entry is None or entry["samples"] == entry["skipped"]:
        return NO_VALUE, "none"
    if entry["failed"] and entry["failed"] == entry["samples"] - entry["skipped"]:
        return FAIL, "fail"
    return format_value(column.spec, entry["values"].get(column.spec.name)), "number"


def value_cells(
    data: ReportData, cell: Callable[[Column, Any], tuple[str, str]], key: Any
) -> list[Html]:
    return [
        el("td", text, class_=f"{kind} {'introspection' if column.introspection else ''}".strip())
        for column in data.columns
        for text, kind in [cell(column, key)]
    ]


def column_headers(data: ReportData) -> list[Html]:
    return [
        el("th", column.label, class_="number introspection" if column.introspection else "number")
        for column in data.columns
    ]


# === names and links ===


def short_page(page: str) -> str:
    """`1d507bc2-87e…1f616d09edf6` for names longer than 25 characters."""
    return page if len(page) <= 25 else f"{page[:12]}…{page[-12:]}"


def score_title(score: Score) -> str:
    """The title, `unknown title` for `null`, `no title` for `false`."""
    return metadata_text(score.title_description, "title")


def score_author(score: Score) -> str:
    return metadata_text(score.author, "author")


def score_name(score: Score) -> str:
    return f"{score_title(score)} / {score_author(score)}"


def metadata_text(value: str | None | bool, noun: str) -> str:
    if value is None:
        return f"unknown {noun}"
    if value is False:
        return f"no {noun}"
    return str(value)


def page_anchor(page: str) -> str:
    return f"page-{page}"


def sample_anchor(sample: SampleId) -> str:
    return f"sample-{sample.page}-{sample.subdivision}"


def pages_link(data: ReportData, sample: SampleId | None, page: str) -> str:
    """The sample's (or page's) folder in `pages/`, relative to `reports/`."""
    if sample is None:
        return f"../pages/{page}/"
    return f"../pages/{sample.relative_path(data.level)}/"


def sample_label(data: ReportData, sample: SampleId, to_row: bool = False) -> Html:
    """`page / 3`: the page links to its row in Pages, the subdivision to its folder.

    With `to_row`, the subdivision links to the sample's row in Samples instead.
    """
    page = el("a", short_page(sample.page), href=f"#{page_anchor(sample.page)}")
    if data.level == SubdivisionLevel.PAGE or sample.subdivision is None:
        return el("span", page, " ", el("a", "(folder)", href=pages_link(data, None, sample.page)))
    target = f"#{sample_anchor(sample)}" if to_row else pages_link(data, sample, sample.page)
    return el("span", page, " / ", el("a", sample.subdivision, href=target))


def section(anchor: str, title: str, *content: object) -> Html:
    return el("section", el("h2", title), *content, id=anchor)


def nice_ceiling(value: float) -> float:
    """1, 2, 2.5 or 5 times a power of ten, at least `value`."""
    if value <= 0:
        return 1.0
    magnitude = 10 ** math.floor(math.log10(value))
    for step in (1, 2, 2.5, 5, 10):
        if step * magnitude >= value:
            return step * magnitude
    return 10 * magnitude
