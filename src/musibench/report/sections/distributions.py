"""Distributions: per value, the per-sample values sorted, the statistics and the micro value."""

from typing import Any

from ...prediction.check import plural
from ...samples import SubdivisionLevel
from ..charts import bar_chart
from ..common import format_value, section
from ..data import Column, ReportData
from ..html import Html, el


def render(data: ReportData) -> Html:
    if not data.columns:
        return Html("")
    level = data.level.value.lower()
    parts = []
    for column in data.columns:
        split = column.binding.split
        micro = split["values"].get(column.spec.name)
        values = [
            (value, result.status == "failed")
            for result in column.binding.samples.values()
            if result.status != "skipped"
            and (value := result.values.get(column.spec.name)) is not None
        ]
        noun = "page" if data.level == SubdivisionLevel.PAGE else level.rstrip("s")
        title = (
            f"{column.label} per sample ({plural(len(values), noun)}, sorted from best to worst)"
        )
        parts.append(
            el(
                "figure",
                el("figcaption", title),
                bar_chart(values, micro, column.spec, title),
                el("p", statistics(column, split["distribution"].get(column.spec.name))),
                el(
                    "p",
                    f"micro-averaged over the split: {format_value(column.spec, micro)} "
                    "(dashed line); the statistics are over per-sample values",
                    class_="note",
                ),
                class_="distribution",
            )
        )
        if data.level != SubdivisionLevel.PAGE:
            page_values = [
                (page["values"][column.spec.name], page["failed"] == page["samples"] > 0)
                for page in column.binding.aggregates["pages"]
                if page["values"].get(column.spec.name) is not None
            ]
            page_title = f"{column.label} per page ({plural(len(page_values), 'page')})"
            parts.append(
                el(
                    "figure",
                    el("figcaption", page_title),
                    bar_chart(page_values, micro, column.spec, page_title),
                    class_="distribution small",
                )
            )
    return section("distributions", "Distributions", parts)


def statistics(column: Column, distribution: dict[str, Any] | None) -> str:
    if not distribution:
        return "no per-sample values"
    names = [("min", "min"), ("p10", "p10"), ("median", "median"), ("p90", "p90"), ("max", "max")]
    return "   ".join(
        f"{label} {format_value(column.spec, distribution.get(key))}" for label, key in names
    )
