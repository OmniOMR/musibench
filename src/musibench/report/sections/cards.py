"""Samples to look at: the best, median and worst samples, each as a card.

Building a card is in two steps, so that the scores of all cards can be
rendered in one MuseScore run (`report/rendering.py`): `prepare` chooses the
samples and asks the primary metric to draw them, and `render` lays the cards
out once the scores are rendered.
"""

import base64
import io
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ...metrics.base import Alignment, Image, RendersSamples, SampleView, ScoreToRender
from ...samples import SampleId
from ..common import sample_cell, sample_label, sample_rows, section
from ..data import Column, ReportData
from ..html import Html, el
from ..rendering import Rendering

GROUP_SIZE = 3
IMAGE_WIDTH = 1600


@dataclass
class Card:
    group: str
    position: int
    count: int
    sample: SampleId
    view: SampleView | None
    problem: str | None
    """Why the metric drew nothing for this sample."""

    changes: dict[str, Any] | None
    """What the invisible header normalization changed in the predicted file."""

    raw_file: Path | None


def choose(data: ReportData) -> list[tuple[str, list[SampleId]]]:
    """Best, median and worst samples, each sample in the first group it falls into."""
    primary = data.primary
    if primary is None:
        return []
    eligible = [
        sample
        for sample in sample_rows(data)
        if (result := primary.binding.samples.get(sample)) is not None
        and result.status == "ok"
        and result.values.get(primary.spec.name) is not None
    ]
    worst = eligible[:GROUP_SIZE]
    # the best value first, and among equal values the largest sample, which says more
    best = sorted(eligible, key=lambda sample: best_first_key(primary, sample))[:GROUP_SIZE]
    middle = (len(eligible) - 1) / 2
    median = sorted(eligible, key=lambda sample: abs(eligible.index(sample) - middle))[:GROUP_SIZE]
    median.sort(key=eligible.index)

    groups = []
    taken: set[SampleId] = set()
    for name, samples in (("best", best), ("median", median), ("worst", worst)):
        kept = [sample for sample in samples if sample not in taken]
        taken.update(kept)
        if kept:
            groups.append((name, kept))
    return groups


def best_first_key(primary: Column, sample: SampleId) -> tuple[float, float, str]:
    result = primary.binding.samples[sample]
    value = result.values[primary.spec.name]
    assert value is not None, "samples without a value are never chosen"
    goodness = -value if primary.spec.better == "lower" else value
    return (-goodness, -(result.size or 0.0), str(sample))


def prepare(data: ReportData) -> list[Card]:
    primary = data.primary
    cards: list[Card] = []
    if primary is None:
        return cards
    binding = primary.binding
    gold_samples = {sample.id: sample for sample in data.samples}
    for group, samples in choose(data):
        for position, sample in enumerate(samples, start=1):
            gold = gold_samples[sample].folder / str(binding.record.gold_file)
            raw = data.folder.predicted_file(sample, binding.record.predicted_file)
            normalized = data.normalized_file(binding, sample)
            predicted = normalized or (raw if raw.is_file() else None)
            changes = None
            if normalized is not None and data.header is not None:
                header_result = data.header.samples.get(sample)
                changes = (header_result.extra or {}).get("changes") if header_result else None

            view, problem = None, None
            metric = binding.metric
            if not isinstance(metric, RendersSamples):
                problem = f"{binding.record.metric} does not draw its samples"
            else:
                result = binding.samples[sample]
                try:
                    view = metric.render_sample(
                        gold, predicted, binding.store.read_diagnostics(result)
                    )
                except Exception as error:
                    problem = f"{binding.record.metric} could not draw the sample: {error}"
            cards.append(Card(group, position, len(samples), sample, view, problem, changes, raw))
    return cards


def scores(cards: list[Card]) -> list[ScoreToRender]:
    """Every score the cards want rendered, in order."""
    return [
        figure
        for card in cards
        if card.view is not None
        for figure in card.view.figures
        if isinstance(figure, ScoreToRender)
    ]


def render(data: ReportData, cards: list[Card], renderings: dict[int, Rendering] | None) -> Html:
    """The cards; `renderings` by `id` of the `ScoreToRender`, `None` without MuseScore."""
    if not cards:
        return Html("")
    return section(
        "samples-to-look-at",
        "Samples to look at",
        el(
            "p",
            "The best, median and worst samples by the primary value, failed samples left out.",
            class_="note",
        ),
        [card_html(data, card, renderings) for card in cards],
    )


def card_html(data: ReportData, card: Card, renderings: dict[int, Rendering] | None) -> Html:
    values = []
    for column in data.columns:
        text, _ = sample_cell(column, card.sample)
        values.append(el("span", el("b", column.label), f" {text}", class_="value"))
    execution = data.executions.get(card.sample)
    if execution is not None and execution.seconds is not None:
        values.append(el("span", f"{execution.seconds:.1f} s", class_="value"))

    content: list[Html] = [
        el(
            "div",
            el("span", f"{card.group.upper()} {card.position} of {card.count}", class_="group"),
            sample_label(data, card.sample),
            class_="card-title",
        ),
        el("div", values, class_="card-values"),
    ]
    image = input_image(data, card.sample)
    if image is not None:
        content.append(figure(f"input {image[0]}", image[1], "image/jpeg"))

    if card.changes:
        described = ", ".join(
            describe_change(kind, change) for kind, change in card.changes.items()
        )
        content.append(
            el(
                "p",
                f"invisible header rewritten to the gold's: {described} — ",
                el("a", "the model's own file", href=f"../{relative_raw(data, card)}"),
                class_="normalized",
            )
        )
    if card.problem is not None:
        content.append(el("p", card.problem, class_="note"))
    if card.view is not None:
        for item in card.view.figures:
            if isinstance(item, Image):
                content.append(figure(item.caption, item.data, item.media_type))
            elif isinstance(item, Alignment):
                content.append(alignment(item))
            elif renderings is None:
                content.append(
                    el(
                        "p",
                        f"{item.caption}: not rendered, MuseScore is not available",
                        class_="note",
                    )
                )
            else:
                rendering = renderings.get(id(item))
                if rendering is not None and rendering.png is not None:
                    content.append(figure(item.caption, rendering.png, "image/png"))
                else:
                    problem = rendering.problem if rendering is not None else "not rendered"
                    content.append(
                        el("p", f"{item.caption}: not rendered, {problem}", class_="note")
                    )
        content.extend(el("p", line, class_="card-line") for line in card.view.lines)
    return el("article", content, class_="card")


def describe_change(kind: str, change: Any) -> str:
    if isinstance(change, dict):
        return ", ".join(f"{kind} {where} {what}" for where, what in change.items())
    return f"{kind} {change}"


def relative_raw(data: ReportData, card: Card) -> str:
    assert card.raw_file is not None
    return str(card.raw_file.relative_to(data.folder.path))


def alignment(item: Alignment) -> Html:
    """The pairs as columns of two tokens, wrapping like text; a gap is an empty cell."""
    pairs = []
    for gold, predicted in item.pairs:
        if predicted is None:
            kind = "deleted"
        elif gold is None:
            kind = "inserted"
        else:
            kind = "equal" if gold == predicted else "substituted"
        pairs.append(
            el(
                "span",
                el("span", gold if gold is not None else "", class_="gold"),
                el("span", predicted if predicted is not None else "", class_="predicted"),
                class_=f"pair {kind}",
            )
        )
    legend = el(
        "span",
        el("span", "substituted", class_="pair substituted"),
        " ",
        el("span", "deleted", class_="pair deleted"),
        " ",
        el("span", "inserted", class_="pair inserted"),
        class_="legend",
    )
    return el(
        "figure",
        el("figcaption", item.caption, " ", legend),
        el("div", pairs, class_="alignment"),
    )


def figure(caption: str, payload: bytes, media_type: str) -> Html:
    if media_type == "image/svg+xml":
        image: Html = Html(payload.decode("utf-8"))
    else:
        encoded = base64.b64encode(payload).decode("ascii")
        image = el("img", src=f"data:{media_type};base64,{encoded}", alt=caption)
    return el("figure", el("figcaption", caption), image)


def input_image(data: ReportData, sample: SampleId) -> tuple[str, bytes] | None:
    """The first input file, if it is an image, scaled down and as JPEG."""
    gold = next((gold for gold in data.samples if gold.id == sample), None)
    if gold is None:
        return None
    for name in data.manifest.input_files:
        path = gold.folder / name
        if path.suffix.lower() in (".jpg", ".jpeg", ".png") and path.is_file():
            return name, scaled_jpeg(path)
    return None


def scaled_jpeg(path: Path) -> bytes:
    try:
        from PIL import Image as Pillow
    except ImportError:
        return path.read_bytes()
    with Pillow.open(path) as opened:
        image = opened.convert("RGB")
    if image.width > IMAGE_WIDTH:
        image = image.resize((IMAGE_WIDTH, round(image.height * IMAGE_WIDTH / image.width)))
    buffer = io.BytesIO()
    image.save(buffer, format="JPEG", quality=80)
    return buffer.getvalue()
