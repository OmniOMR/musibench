"""Metrics: the legend of the columns, one row per value, and a line per metric."""

from ...metrics.registry import find
from ..common import section
from ..data import ReportData
from ..html import Html, el

DOCS = "https://github.com/OmniOMR/musibench/blob/main/docs/"


def render(data: ReportData) -> Html:
    header = ["Column", "Metric", "Value", "Gold file", "Predicted file", "Kind", "Better"]
    header += ["Version", "Evaluated"]
    rows = [
        el(
            "tr",
            el("td", el("code", column.label)),
            el("td", el("code", column.metric)),
            el("td", column.spec.name),
            el("td", el("code", column.binding.record.gold_file)),
            el("td", el("code", column.binding.record.predicted_file)),
            el("td", column.binding.record.kind),
            el("td", column.spec.better),
            el("td", column.binding.record.metric_version),
            el("td", column.binding.record.evaluated_at),
            class_="introspection" if column.introspection else None,
        )
        for column in data.columns
    ]

    described = []
    seen = set()
    for binding in data.bindings:
        if binding.record.metric in seen:
            continue
        seen.add(binding.record.metric)
        entry = find(binding.record.metric)
        name = (
            el("a", binding.record.metric, href=DOCS + entry.page)
            if entry
            else binding.record.metric
        )
        described.append(
            el(
                "p",
                el("strong", name),
                f": {binding.record.description} Size: the {binding.record.size_description}.",
            )
        )

    if not rows:
        return section("metrics", "Metrics", el("p", "No metric has been computed yet."))
    return section(
        "metrics",
        "Metrics",
        el("table", el("thead", el("tr", [el("th", name) for name in header])), el("tbody", rows)),
        described,
    )
