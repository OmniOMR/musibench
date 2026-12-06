"""Metric-specific analyses: the tables a metric builds from the diagnostics of its samples."""

from ...metrics.base import Analyzes, Table
from ..common import section
from ..data import LoadedBinding, ReportData
from ..html import Html, el


def render(data: ReportData) -> Html:
    parts: list[Html] = []
    for binding in data.bindings:
        metric = binding.metric
        if not isinstance(metric, Analyzes):
            continue
        for table in metric.analyze(diagnostics_of(binding)):
            parts.append(table_html(binding, table))
    if not parts:
        return Html("")
    return section("analyses", "Metric-specific analyses", parts)


def diagnostics_of(binding: LoadedBinding) -> list[dict[str, object]]:
    """The diagnostics of the evaluated samples (ok and failed) that have them."""
    return [
        diagnostics
        for result in binding.samples.values()
        if result.status != "skipped"
        and (diagnostics := binding.store.read_diagnostics(result)) is not None
    ]


def table_html(binding: LoadedBinding, table: Table) -> Html:
    def cell(value: object) -> Html:
        if value is None:
            return el("td", "—", class_="none")
        if isinstance(value, float):
            return el("td", f"{value:.2f}", class_="number")
        if isinstance(value, int):
            return el("td", value, class_="number")
        return el("td", value)

    numeric = [
        bool(table.rows) and all(isinstance(row[index], int | float) for row in table.rows)
        for index in range(len(table.columns))
    ]
    header = [
        el("th", name, class_="number" if number else None)
        for name, number in zip(table.columns, numeric, strict=True)
    ]
    return el(
        "div",
        el(
            "h3",
            f"{binding.record.metric} ({binding.record.gold_file} vs. "
            f"{binding.record.predicted_file}): {table.title}",
        ),
        el(
            "table",
            el("thead", el("tr", header)),
            el("tbody", [el("tr", [cell(value) for value in row]) for row in table.rows]),
        ),
        el("p", table.note, class_="note") if table.note else Html(""),
        class_="analysis",
    )
