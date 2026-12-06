"""OMR-NED, computed by `musicdiff` (docs/metrics/omr-ned.md).

`evaluate_sample` is `musicdiff._diff_omr_ned_metrics` of `musicdiff` 6.0 taken
apart, so that a predicted file that cannot be parsed is reported rather than
silently compared as an empty score. The numbers are the same: the reference
test in `tests/reference/omr-ned/` checks them against `musicdiff.diff_ml_training`.
"""

from collections import Counter
from pathlib import Path
from typing import Any, ClassVar, Literal

from .base import (
    Diagnostics,
    GoldUnusable,
    SampleView,
    ScoreToRender,
    State,
    SumMetric,
    Table,
    ValueSpec,
    ratio,
)
from .musicdiff_io import empty_score, marked_musicxml, parse_gold, parse_predicted


class OmrNed(SumMetric):
    NAME: ClassVar[str] = "omr-ned"
    VERSION: ClassVar[str] = "1.0.0"
    KIND: ClassVar[Literal["comparison", "introspection"]] = "comparison"
    GOLD_FILES: ClassVar[tuple[str, ...]] = (
        "transcription.musicxml",
        "transcription.mei",
        "transcription.krn",
    )
    PREDICTED_FILES: ClassVar[tuple[str, ...]] = GOLD_FILES
    VALUES: ClassVar[tuple[ValueSpec, ...]] = (ValueSpec("NED", "NED", "fraction", "lower"),)
    DESCRIPTION: ClassVar[str] = (
        "Normalized edit distance between the gold and the predicted score, computed by musicdiff."
    )
    SIZE_DESCRIPTION: ClassVar[str] = "notation size of the gold and the predicted score together"
    DEPENDENCIES: ClassVar[tuple[str, ...]] = ("musicdiff", "music21", "converter21")

    def evaluate_sample(self, gold: Path, pred: Path | None) -> tuple[State, Diagnostics | None]:
        comparison = MusicdiffRun(gold, pred)
        state = {
            "edit_distance": comparison.edit_distance,
            "gold_size": comparison.annotated_gold.notation_size(),
            "predicted_size": comparison.annotated_predicted.notation_size(),
        }
        diagnostics = {
            "edits_by_kind": comparison.edits_by_kind(),
            "syntax_errors_fixed": comparison.annotated_predicted.num_syntax_errors_fixed,
        }
        return state, diagnostics

    # === report support ===

    def render_sample(
        self, gold: Path, pred: Path | None, diagnostics: Diagnostics | None
    ) -> SampleView:
        """The gold and the predicted score, with the edits `musicdiff` marks in red."""
        from musicdiff import Visualization

        comparison = MusicdiffRun(gold, pred)
        Visualization.mark_diffs(
            comparison.predicted_score, comparison.gold_score, comparison.operations
        )
        edits = comparison.edits_by_kind()
        line = "edits: " + (
            ", ".join(f"{kind_name(kind)} {cost}" for kind, cost in by_cost(edits))
            if edits
            else "none"
        )
        predicted_caption = "nothing predicted" if pred is None else f"predicted {pred.name}"
        return SampleView(
            figures=(
                ScoreToRender(f"gold {gold.name}", marked_musicxml(comparison.gold_score)),
                ScoreToRender(
                    f"{predicted_caption} (edits in red)",
                    marked_musicxml(comparison.predicted_score),
                ),
            ),
            lines=(line,),
        )

    def analyze(self, diagnostics: list[Diagnostics]) -> list[Table]:
        """The edit distance of the samples by `musicdiff`'s kinds of edits."""
        total: Counter[str] = Counter()
        for sample in diagnostics:
            total.update(sample.get("edits_by_kind", {}))
        everything = sum(total.values())
        rows = tuple(
            (kind_name(kind), cost, 100 * cost / everything) for kind, cost in by_cost(total)
        )
        return [
            Table(
                title="edits by kind",
                columns=("kind of edit", "edit cost", "% of all edits"),
                rows=rows,
                note=(
                    "The edit distance of all evaluated samples (failed ones included), "
                    "by musicdiff's own categories (Visualization.get_edit_distances_dict)."
                ),
            )
        ]

    def finalize(self, state: State) -> dict[str, float | None]:
        return {"NED": ratio(state["edit_distance"], state["gold_size"] + state["predicted_size"])}

    def size(self, state: State) -> float:
        return float(state["gold_size"] + state["predicted_size"])


class MusicdiffRun:
    """One run of `musicdiff` on a sample, as `_diff_omr_ned_metrics` does it."""

    def __init__(self, gold: Path, pred: Path | None) -> None:
        from musicdiff import AnnScore, Comparison, DetailLevel

        self.detail = DetailLevel.Default
        self.predicted_score: Any = empty_score() if pred is None else parse_predicted(pred)
        self.gold_score: Any = parse_gold(gold)
        if len(list(self.gold_score.parts)) == 0:
            raise GoldUnusable("the gold score has no parts")
        self.annotated_predicted: Any = AnnScore(self.predicted_score, self.detail)
        self.annotated_gold: Any = AnnScore(self.gold_score, self.detail)
        self.operations, self.edit_distance = Comparison.annotated_scores_diff(
            self.annotated_predicted, self.annotated_gold
        )

    def edits_by_kind(self) -> dict[str, int]:
        """`musicdiff`'s categories with a cost, e.g. `{"wrong note OMR-ED": 32}`."""
        from musicdiff import Visualization

        edits = Visualization.get_edit_distances_dict(
            self.operations, self.annotated_predicted.num_syntax_errors_fixed, self.detail
        )
        return {kind: cost for kind, cost in edits.items() if cost}


def kind_name(kind: str) -> str:
    """`wrong note OMR-ED` as `wrong note`."""
    return kind.removesuffix(" OMR-ED")


def by_cost(edits: dict[str, int]) -> list[tuple[str, int]]:
    """The kinds of edits, the most costly first."""
    return sorted(edits.items(), key=lambda item: (-item[1], item[0]))
