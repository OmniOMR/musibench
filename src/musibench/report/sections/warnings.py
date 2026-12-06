"""Warnings: what makes the numbers below less trustworthy. Shown only when there is any."""

from ...prediction.check import plural
from ..common import section
from ..data import ReportData
from ..html import Html, el


def lines(data: ReportData) -> list[str]:
    """Stale bindings, an incomplete prediction, the dataset version, then the rest."""
    found = []
    for binding in data.bindings:
        reason = binding.stale_reason()
        if reason is not None:
            found.append(
                f"{reason}. Its values are stale. Run `musibench evaluate` again to recompute them."
            )
    for record in data.incomplete:
        found.append(
            f"{record.metric} ({record.predicted_file}) was not finished, so the report leaves it "
            "out. Run `musibench evaluate` again to finish it."
        )
    incomplete = data.check.incomplete()
    if incomplete:
        found.append(
            f"The prediction is incomplete: {len(incomplete)} of "
            f"{plural(len(data.samples), 'sample')} miss an output file. They are counted as "
            "failures. Resume the prediction with `musibench predict --resume`."
        )
    found.extend(data.check.warnings)
    found.extend(data.notes)
    return found


def render(data: ReportData) -> Html:
    found = lines(data)
    if not found:
        return Html("")
    return section("warnings", "Warnings", el("ul", [el("li", line) for line in found]))
