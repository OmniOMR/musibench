"""OMR-NED, computed by `musicdiff` (docs/metrics/omr-ned.md).

`evaluate_sample` is `musicdiff._diff_omr_ned_metrics` of `musicdiff` 6.0 taken
apart, so that a predicted file that cannot be parsed is reported rather than
silently compared as an empty score. The numbers are the same: the reference
test in `tests/reference/omr-ned/` checks them against `musicdiff.diff_ml_training`.
"""

from pathlib import Path
from typing import ClassVar, Literal

from .base import Diagnostics, GoldUnusable, State, SumMetric, ValueSpec, ratio
from .musicdiff_io import empty_score, parse_gold, parse_predicted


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
        from musicdiff import AnnScore, Comparison, DetailLevel, Visualization

        detail = DetailLevel.Default
        predicted_score = empty_score() if pred is None else parse_predicted(pred)
        gold_score = parse_gold(gold)
        if len(list(gold_score.parts)) == 0:
            raise GoldUnusable("the gold score has no parts")

        annotated_predicted = AnnScore(predicted_score, detail)
        annotated_gold = AnnScore(gold_score, detail)
        operations, edit_distance = Comparison.annotated_scores_diff(
            annotated_predicted, annotated_gold
        )
        edits_by_kind = Visualization.get_edit_distances_dict(
            operations, annotated_predicted.num_syntax_errors_fixed, detail
        )

        state = {
            "edit_distance": edit_distance,
            "gold_size": annotated_gold.notation_size(),
            "predicted_size": annotated_predicted.notation_size(),
        }
        diagnostics = {
            "edits_by_kind": {kind: cost for kind, cost in edits_by_kind.items() if cost},
            "syntax_errors_fixed": annotated_predicted.num_syntax_errors_fixed,
        }
        return state, diagnostics

    def finalize(self, state: State) -> dict[str, float | None]:
        return {"NED": ratio(state["edit_distance"], state["gold_size"] + state["predicted_size"])}

    def size(self, state: State) -> float:
        return float(state["gold_size"] + state["predicted_size"])
