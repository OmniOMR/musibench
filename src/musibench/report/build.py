"""Building `reports/` from a prediction folder: the HTML, then the PDF.

The steps are in docs/architecture.md#report: load everything into
`ReportData`, choose and draw the cards, render their scores in one MuseScore
run, lay out the sections, write `report.html` and print it to `report.pdf`.
"""

from dataclasses import dataclass, field
from importlib import resources
from pathlib import Path

from ..evaluation.store import write_atomically
from ..prediction.folder import PredictionFolder
from ..workspace import Workspace
from .data import ReportData, load_report_data
from .html import Html, el, raw
from .pdf import PrintingFailed, print_pdf
from .rendering import Rendering, RenderingFailed, render_scores
from .sections import (
    analyses,
    cards,
    distributions,
    failures,
    header,
    metrics,
    summary,
    tables,
    time,
    warnings,
)
from .tools import find_chromium, find_musescore

HTML_FILE = "report.html"
PDF_FILE = "report.pdf"


@dataclass
class BuiltReport:
    html: Path
    pdf: Path | None
    notes: list[str] = field(default_factory=list)
    """What the user should know: why there is no PDF, why scores were not rendered."""


def build_report(
    folder: PredictionFolder, workspace: Workspace, order: list[str] | None = None
) -> BuiltReport:
    """Writes `reports/report.html`, and `reports/report.pdf` if Chromium is there.

    `order` names the binding folders in the order of the evaluation.
    Raises `PredictionUnusable` like `musibench evaluate`.
    """
    data = load_report_data(folder, workspace, order)
    notes: list[str] = []

    prepared = cards.prepare(data)
    renderings = render_cards(data, prepared, workspace)
    html_path = folder.reports_path / HTML_FILE
    folder.reports_path.mkdir(parents=True, exist_ok=True)
    write_atomically(html_path, page(data, prepared, renderings))

    pdf_path: Path | None = folder.reports_path / PDF_FILE
    chromium = find_chromium(workspace)
    if chromium.path is None:
        pdf_path = None
        notes.append(
            f"{chromium.problem} Only the HTML was built; print it from a browser to get a PDF, "
            "or set CHROMIUM in .env."
        )
    else:
        assert pdf_path is not None
        try:
            print_pdf(chromium.path, html_path, pdf_path)
        except PrintingFailed as error:
            pdf_path = None
            notes.append(f"{error}. Only the HTML was built.")
    return BuiltReport(html_path, pdf_path, notes + data.notes)


def render_cards(
    data: ReportData, prepared: list[cards.Card], workspace: Workspace
) -> dict[int, Rendering] | None:
    """The renderings of the cards' scores by the `id` of each score, `None` without MuseScore."""
    wanted = cards.scores(prepared)
    if not wanted:
        return {}
    musescore = find_musescore(workspace)
    if musescore.path is None:
        data.notes.append(
            f"{musescore.problem} The scores of the cards are not rendered "
            "(see docs/setting-up-musibench-on-your-machine.md)."
        )
        return None
    try:
        rendered = render_scores(musescore.path, [score.musicxml for score in wanted])
    except RenderingFailed as error:
        data.notes.append(f"{error}. The scores of the cards are not rendered.")
        return None
    return {id(score): rendering for score, rendering in zip(wanted, rendered, strict=True)}


def page(
    data: ReportData, prepared: list[cards.Card], renderings: dict[int, Rendering] | None
) -> str:
    """The whole HTML document."""
    title = f"{data.manifest.model_name} on {data.manifest.dataset_name} — Musibench report"
    body = [
        header.render(data),
        warnings.render(data),
        metrics.render(data),
        summary.render(data) if data.columns else Html(""),
        distributions.render(data),
        tables.render_scores(data) if data.columns else Html(""),
        tables.render_pages(data) if data.columns else Html(""),
        tables.render_samples(data) if data.columns else Html(""),
        cards.render(data, prepared, renderings),
        analyses.render(data),
        failures.render(data),
        time.render(data),
    ]
    document = el(
        "html",
        el(
            "head",
            el("meta", charset="utf-8"),
            el("meta", name="viewport", content="width=device-width, initial-scale=1"),
            el("title", title),
            el("style", raw(stylesheet())),
        ),
        el("body", el("main", body)),
        lang="en",
    )
    return "<!DOCTYPE html>\n" + document + "\n"


def stylesheet() -> str:
    return resources.files("musibench.report").joinpath("assets/report.css").read_text("utf-8")
