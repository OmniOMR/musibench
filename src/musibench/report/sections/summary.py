"""Summary: the split's values, micro-averaged, and how many samples each one counts."""

from typing import Any

from ...prediction.check import plural
from ...prediction.cli_runner import format_seconds
from ..common import column_headers, format_percent, format_value, section
from ..data import Column, ReportData
from ..html import Html, el


def render(data: ReportData) -> Html:
    manifest = data.manifest
    values = [
        el(
            "td",
            split_cell(column),
            class_="number introspection" if column.introspection else "number",
        )
        for column in data.columns
    ]
    split_table = el(
        "table",
        el("thead", el("tr", el("th", ""), column_headers(data))),
        el("tbody", el("tr", el("th", f"{manifest.dataset_name}, {manifest.split}"), values)),
        class_="values",
    )
    return section(
        "summary",
        "Summary",
        el("p", "Over the whole split, micro-averaged: all errors divided by all sizes."),
        split_table,
        el("h3", "Coverage"),
        coverage(data),
    )


def split_cell(column: Column) -> str:
    split = column.binding.split
    if split["samples"] == split["skipped"]:
        return "—"
    return format_value(column.spec, split["values"].get(column.spec.name))


def coverage(data: ReportData) -> Html:
    """Per predicted file, then per group of its values: evaluated, failed, skipped, no value."""
    header = el(
        "tr",
        el("th", ""),
        el("th", "evaluated", class_="number"),
        el("th", "failed", class_="number"),
        el("th", "skipped (no gold)", class_="number"),
        el("th", "no per-sample value", class_="number"),
    )
    rows = []
    for failures in data.failures:
        file = failures.record.predicted_file
        split = failures.split
        failed = int(split["values"]["failed"])
        rows.append(
            el(
                "tr",
                el("th", el("code", file)),
                el("td", split["samples"], class_="number"),
                el("td", f"{failed} ({format_percent(split['values']['rate'])})", class_="number"),
                el("td", "", class_="number"),
                el("td", "", class_="number"),
                class_="file",
            )
        )
        for labels, split_of, no_value in groups(
            [column for column in data.columns if column.binding.record.predicted_file == file]
        ):
            rows.append(
                el(
                    "tr",
                    el("th", labels, class_="indented"),
                    el("td", split_of["ok"] + split_of["failed"], class_="number"),
                    el("td", split_of["failed"], class_="number"),
                    el("td", split_of["skipped"], class_="number"),
                    el("td", no_value, class_="number"),
                )
            )
    if data.time is not None:
        rows.append(el("tr", el("th", "time"), el("td", time_summary(data), colspan=4)))
    return el("table", el("thead", header), el("tbody", rows), class_="coverage")


def groups(columns: list[Column]) -> list[tuple[str, dict[str, Any], int]]:
    """Values of one binding with the same counts share a row: `CS-notes, CS-context`."""
    found: list[tuple[list[str], dict[str, Any], int, str]] = []
    for column in columns:
        split = column.binding.split
        no_value = int(split["no_value"].get(column.spec.name, 0))
        if found and found[-1][3] == column.binding.folder_name and found[-1][2] == no_value:
            found[-1][0].append(column.label)
        else:
            found.append(([column.label], split, no_value, column.binding.folder_name))
    return [(", ".join(labels), split, no_value) for labels, split, no_value, _ in found]


def time_summary(data: ReportData) -> str:
    assert data.time is not None
    state = data.time.split["state"] or {}
    values = data.time.split["values"]
    timed = int(state.get("timed", 0))
    coverage = f"{timed} of {plural(len(data.samples), 'sample')} timed"
    if not timed:
        return f"not recorded, {coverage}"
    return (
        f"{format_seconds(values['total'])} total, {format_seconds(values['mean'])} per sample, "
        f"{coverage}"
    )
