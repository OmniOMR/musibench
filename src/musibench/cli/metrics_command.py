"""`musibench metrics`: the metrics that can be chosen with `--metric`.

The pseudo-metrics (*header-normalization*, *failures*, *time*) are always computed, so they are not
listed (see docs/evaluating-a-prediction.md#choose-the-metrics-yourself). `DEFAULT` says
whether a metric is computed without `--metric`.
"""

import argparse
from collections.abc import Sequence

NAME = "metrics"

DESCRIPTION = "List the metrics that can evaluate a prediction"

COLUMN_GAP = 2


def define_parser(parser: argparse.ArgumentParser) -> None:
    pass


def execute(parser: argparse.ArgumentParser, args: argparse.Namespace) -> None:
    from ..metrics.registry import REGISTRY

    rows = [
        (
            metric.NAME,
            metric.KIND,
            "yes" if entry.by_default else "no",
            abbreviate(metric.GOLD_FILES),
            abbreviate(metric.PREDICTED_FILES),
        )
        for entry, metric in (
            (entry, entry.load()) for entry in REGISTRY if not entry.always_computed
        )
    ]
    if not rows:
        print("No metrics are available yet.")
        return
    header = ("METRIC", "KIND", "DEFAULT", "GOLD FILES", "PREDICTED FILES")
    print("\n".join(format_table(header, rows)))


def abbreviate(file_names: tuple[str, ...]) -> str:
    """`transcription.{musicxml,mei,krn}` for files that differ only in their suffix.

    Files are grouped by everything before the last dot, in the order they are
    declared, and the groups are separated by commas.
    """
    groups: dict[str, list[str]] = {}
    for name in file_names:
        stem, dot, suffix = name.rpartition(".")
        if dot:
            groups.setdefault(stem, []).append(suffix)
        else:
            groups.setdefault(name, [])

    parts: list[str] = []
    for stem, suffixes in groups.items():
        if not suffixes:
            parts.append(stem)
        elif len(suffixes) == 1:
            parts.append(f"{stem}.{suffixes[0]}")
        else:
            parts.append(f"{stem}.{{{','.join(suffixes)}}}")
    return ", ".join(parts)


def format_table(header: Sequence[str], rows: Sequence[Sequence[str]]) -> list[str]:
    """Left-aligned columns, as wide as their widest cell, with no trailing spaces."""
    widths = [max(len(row[i]) for row in [header, *rows]) for i in range(len(header))]
    return [
        "".join(
            cell.ljust(width + COLUMN_GAP) for cell, width in zip(row, widths, strict=True)
        ).rstrip()
        for row in [header, *rows]
    ]
