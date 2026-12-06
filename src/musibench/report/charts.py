"""The sorted bar charts of Distributions, as inline SVG (docs/report-structure.md#distributions).

A chart shows per-sample values sorted from the best to the worst. With more
samples than bars, one bar covers several samples and shows their maximum.
Bars of failed samples have their own color, and the micro-averaged value is a
dashed line. The y axis starts at 0 and ends at the maximum, rounded up.
"""

from dataclasses import dataclass

from ..metrics.base import ValueSpec
from .common import format_value, nice_ceiling
from .html import Html, escape, raw

WIDTH = 760
HEIGHT = 200
LEFT = 56
BOTTOM = 22
TOP = 10
MAX_BARS = 200


@dataclass(frozen=True)
class Bar:
    value: float
    failed: bool


def sorted_bars(values: list[tuple[float, bool]], better: str) -> list[Bar]:
    """The values sorted from the best to the worst, failures after equal values."""
    ordered = sorted(values, key=lambda item: (item[0] if better == "lower" else -item[0], item[1]))
    return [Bar(value, failed) for value, failed in ordered]


def bucket(bars: list[Bar]) -> list[Bar]:
    """At most `MAX_BARS` bars, each the maximum of the samples it covers."""
    if len(bars) <= MAX_BARS:
        return bars
    buckets = []
    for index in range(MAX_BARS):
        group = bars[index * len(bars) // MAX_BARS : (index + 1) * len(bars) // MAX_BARS]
        top = max(group, key=lambda bar: (bar.value, bar.failed))
        buckets.append(top)
    return buckets


def bar_chart(
    values: list[tuple[float, bool]], micro: float | None, spec: ValueSpec, title: str
) -> Html:
    """An SVG chart of `(value, failed)` pairs, sorted from the best to the worst."""
    bars = bucket(sorted_bars(values, spec.better))
    if not bars:
        return Html("")
    scale = 100.0 if spec.unit == "fraction" else 1.0
    highest = max([bar.value for bar in bars] + [micro or 0.0]) * scale
    top = nice_ceiling(highest) / scale
    plot_width = WIDTH - LEFT - 8
    plot_height = HEIGHT - TOP - BOTTOM
    step = plot_width / len(bars)

    def y(value: float) -> float:
        return TOP + plot_height * (1 - value / top)

    shapes = []
    for index, bar in enumerate(bars):
        height = plot_height * bar.value / top
        shapes.append(
            f'<rect x="{LEFT + index * step:.2f}" y="{y(bar.value):.2f}" '
            f'width="{max(step - 0.5, 0.5):.2f}" height="{height:.2f}" '
            f'class="{"bar failed" if bar.failed else "bar"}"/>'
        )
    for fraction in (0.0, 0.5, 1.0):
        level = top * fraction
        shapes.append(
            f'<line x1="{LEFT}" x2="{WIDTH - 8}" y1="{y(level):.2f}" y2="{y(level):.2f}" '
            'class="grid"/>'
            f'<text x="{LEFT - 6}" y="{y(level) + 4:.2f}" class="tick">'
            f"{escape(format_value(spec, level, unit=True))}</text>"
        )
    if micro is not None:
        shapes.append(
            f'<line x1="{LEFT}" x2="{WIDTH - 8}" y1="{y(micro):.2f}" y2="{y(micro):.2f}" '
            'class="micro"/>'
        )
    shapes.append(
        f'<text x="{LEFT}" y="{HEIGHT - 6}" class="axis">best</text>'
        f'<text x="{WIDTH - 8}" y="{HEIGHT - 6}" class="axis end">worst</text>'
    )
    return raw(
        f'<svg class="chart" viewBox="0 0 {WIDTH} {HEIGHT}" width="{WIDTH}" height="{HEIGHT}" '
        f'role="img" xmlns="http://www.w3.org/2000/svg"><title>{escape(title)}</title>'
        f"{''.join(shapes)}</svg>"
    )
