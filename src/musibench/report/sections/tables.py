"""Pages and Samples: every page and every sample with its values, worst first."""

from ...samples import SubdivisionLevel
from ..common import (
    FAIL,
    ROW_LIMIT,
    column_headers,
    limit_rows,
    page_anchor,
    page_cell,
    page_rows,
    pages_link,
    sample_anchor,
    sample_cell,
    sample_label,
    sample_rows,
    section,
    value_cells,
)
from ..data import ReportData
from ..html import Html, el


def render_pages(data: ReportData) -> Html:
    is_page_level = data.level == SubdivisionLevel.PAGE
    primary = data.primary
    header = [el("th", "page")]
    if not is_page_level:
        header += [el("th", "samples", class_="number"), el("th", "failed", class_="number")]
    else:
        header += [el("th", "size", class_="number")]

    rows = []
    for page, left_out in limit_rows(page_rows(data), "pages"):
        if page is None:
            rows.append(el("tr", el("td", left_out, colspan=len(header) + len(data.columns))))
            continue
        name = el("a", page, href=pages_link(data, None, page))
        cells = [el("td", name, class_="page")]
        if not is_page_level:
            entry = primary.binding.pages.get(page) if primary else None
            samples = sum(1 for sample in data.samples if sample.id.page == page)
            failed = entry["failed"] if entry else 0
            cells += [el("td", samples, class_="number"), el("td", failed, class_="number")]
        else:
            [sample] = [sample.id for sample in data.samples if sample.id.page == page]
            result = primary.binding.samples.get(sample) if primary else None
            size = result.size if result is not None and result.size is not None else None
            cells += [el("td", "" if size is None else f"{size:g}", class_="number")]
        rows.append(el("tr", cells, value_cells(data, page_cell, page), id=page_anchor(page)))

    note = (
        "A page's values are micro-averaged over its samples; failed samples count as full "
        f"errors, and a page shows {FAIL} only if all of its samples failed."
    )
    return section(
        "pages",
        "Pages",
        el("p", note, class_="note") if not is_page_level else Html(""),
        el(
            "table",
            el("thead", el("tr", header, column_headers(data))),
            el("tbody", rows),
            class_="values pages",
        ),
        full_list(data, len(page_rows(data)), "aggregates.json"),
    )


def full_list(data: ReportData, count: int, file: str) -> Html:
    """Where the rows left out of a long table are."""
    primary = data.primary
    if count <= ROW_LIMIT or primary is None:
        return Html("")
    path = f"../metrics/{primary.binding.folder_name}/{file}"
    return el("p", "All rows are in ", el("a", el("code", path), href=path), ".", class_="note")


def render_samples(data: ReportData) -> Html:
    if data.level == SubdivisionLevel.PAGE:
        return Html("")
    primary = data.primary
    header = [el("th", "sample"), el("th", "size", class_="number")]
    rows = []
    for sample, left_out in limit_rows(sample_rows(data), "samples"):
        if sample is None:
            rows.append(el("tr", el("td", left_out, colspan=len(header) + len(data.columns))))
            continue
        result = primary.binding.samples.get(sample) if primary else None
        size = "" if result is None or result.size is None else f"{result.size:g}"
        rows.append(
            el(
                "tr",
                el("td", sample_label(data, sample)),
                el("td", size, class_="number"),
                value_cells(data, sample_cell, sample),
                id=sample_anchor(sample),
            )
        )
    size_note = (
        f"Size: the {primary.binding.record.size_description}, the weight of the sample in "
        "the micro-averaged values."
        if primary
        else ""
    )
    return section(
        "samples",
        "Samples",
        el("p", size_note, class_="note"),
        el(
            "table",
            el("thead", el("tr", header, column_headers(data))),
            el("tbody", rows),
            class_="values samples",
        ),
        full_list(data, len(data.samples), "samples.jsonl"),
    )
