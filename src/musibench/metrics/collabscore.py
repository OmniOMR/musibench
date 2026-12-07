"""The CollabScore edit rates, counted on a `musicdiff` comparison (docs/metrics/collabscore.md).

The operations of each category and the gold objects are counted as
`diff_classes.py` of the CollabScore repository counts them, reimplemented
from the metric page (that code is CC BY-NC-SA). The reference test in
`tests/reference/collabscore-edit-rate/` checks the counts against it.
"""

from collections import Counter
from pathlib import Path
from typing import Any, ClassVar, Literal

from .base import Diagnostics, SampleView, ScoreToRender, State, SumMetric, Table, ValueSpec, ratio
from .musicdiff_io import MusicdiffRun, marked_musicxml, parse_gold

CATEGORIES: dict[str, frozenset[str]] = {
    "notes": frozenset(
        {
            "noteins",
            "notedel",
            "headedit",
            "dotins",
            "dotdel",
            "insbeam",
            "delbeam",
            "accidentins",
            "accidentdel",
            "accidentedit",
        }
    ),
    "context": frozenset({"extrains", "extradel", "extrasymboledit"}),
    "lyrics": frozenset({"lyricins", "lyricdel", "lyricedit", "lyricoffsetedit"}),
}
"""The operations each category counts, each as 1 whatever its cost."""

NOT_COUNTED = "not counted"
"""The diagnostics' name for the operations that no category counts."""

VALUE_NAMES = {"notes": "CS-notes", "context": "CS-context", "lyrics": "CS-lyrics"}


def detail_level() -> Any:
    """`NotesAndRests | Signatures | Lyrics`, the level of CollabScore's published results."""
    from musicdiff import DetailLevel

    return DetailLevel.NotesAndRests | DetailLevel.Signatures | DetailLevel.Lyrics


class CollabScoreEditRate(SumMetric):
    NAME: ClassVar[str] = "collabscore-edit-rate"
    VERSION: ClassVar[str] = "1.0.0"
    KIND: ClassVar[Literal["comparison", "introspection"]] = "comparison"
    GOLD_FILES: ClassVar[tuple[str, ...]] = (
        "transcription.musicxml",
        "transcription.mei",
        "transcription.krn",
    )
    PREDICTED_FILES: ClassVar[tuple[str, ...]] = GOLD_FILES
    VALUES: ClassVar[tuple[ValueSpec, ...]] = tuple(
        ValueSpec(name, name, "fraction", "lower") for name in VALUE_NAMES.values()
    )
    DESCRIPTION: ClassVar[str] = (
        "Operations needed to correct the notes, the context (clefs, key and time signatures) "
        "and the lyrics, each divided by the number of such gold objects; computed by musicdiff "
        "and counted as the CollabScore dataset counts them."
    )
    SIZE_DESCRIPTION: ClassVar[str] = "number of gold notes and rests"
    DEPENDENCIES: ClassVar[tuple[str, ...]] = ("musicdiff", "music21", "converter21")

    def evaluate_sample(self, gold: Path, pred: Path | None) -> tuple[State, Diagnostics | None]:
        if pred is None:
            # every gold object deleted, rather than musicdiff's comparison with an empty
            # score, whose one `inspart` no category counts
            counts = gold_counts(annotate_gold(gold))
            state = {
                category: {"operations": counts[category], "gold": counts[category]}
                for category in CATEGORIES
            }
            return state, None

        run = MusicdiffRun(gold, pred, detail_level())
        counts = gold_counts(run.annotated_gold)
        by_category = operations_by_category(run.operations)
        state = {
            category: {
                "operations": sum(by_category[category].values()),
                "gold": counts[category],
            }
            for category in CATEGORIES
        }
        return state, {"operations": by_category}

    def finalize(self, state: State) -> dict[str, float | None]:
        return {
            VALUE_NAMES[category]: ratio(state[category]["operations"], state[category]["gold"])
            for category in CATEGORIES
        }

    def size(self, state: State) -> float:
        return float(state["notes"]["gold"])

    # === report support ===

    def render_sample(
        self, gold: Path, pred: Path | None, diagnostics: Diagnostics | None
    ) -> SampleView:
        """The gold and predicted score marked by `musicdiff`, and the operations counted."""
        run = MusicdiffRun(gold, pred, detail_level())
        run.mark()
        by_category = operations_by_category(run.operations)
        lines = tuple(
            f"{category}: {describe(operations)}"
            for category, operations in by_category.items()
            if operations or category in CATEGORIES
        )
        predicted_caption = "nothing predicted" if pred is None else f"predicted {pred.name}"
        return SampleView(
            figures=(
                ScoreToRender(f"gold {gold.name}", marked_musicxml(run.gold_score)),
                ScoreToRender(
                    f"{predicted_caption} (operations in red)",
                    marked_musicxml(run.predicted_score),
                ),
            ),
            lines=lines,
        )

    def analyze(self, diagnostics: list[Diagnostics]) -> list[Table]:
        """How often each operation occurred, by category, as CollabScore's detail pages."""
        totals: dict[str, Counter[str]] = {
            category: Counter() for category in [*CATEGORIES, NOT_COUNTED]
        }
        for sample in diagnostics:
            for category, operations in sample.get("operations", {}).items():
                totals[category].update(operations)
        rows = []
        for category, operations in totals.items():
            everything = sum(operations.values())
            for name, count in sorted(operations.items(), key=lambda item: (-item[1], item[0])):
                rows.append((category, name, count, 100 * count / everything))
        return [
            Table(
                title="operations by name",
                columns=("category", "operation", "count", "% of the category"),
                rows=tuple(rows),
                note=(
                    "The operations of all evaluated samples with a prediction that could be "
                    "parsed. The operations not counted are in no category, e.g. a missing "
                    "measure (insbar) or a wrong key or time signature (extrainfoedit)."
                ),
            )
        ]


def annotate_gold(gold: Path) -> Any:
    from musicdiff import AnnScore

    from .base import GoldUnusable

    score = parse_gold(gold)
    if len(list(score.parts)) == 0:
        raise GoldUnusable("the gold score has no parts")
    return AnnScore(score, detail_level())


def gold_counts(annotated: Any) -> dict[str, int]:
    """The gold objects of each category over all bars of all parts; a chord is one note."""
    counts = dict.fromkeys(CATEGORIES, 0)
    for part in annotated.part_list:
        for bar in part.bar_list:
            counts["notes"] += len(bar.annot_notes)
            counts["context"] += len(bar.extras_list)
            counts["lyrics"] += len(bar.lyrics_list)
    return counts


def operations_by_category(operations: list[Any]) -> dict[str, dict[str, int]]:
    """The number of operations of each name, by category, and those of no category."""
    result: dict[str, Counter[str]] = {
        category: Counter() for category in [*CATEGORIES, NOT_COUNTED]
    }
    for operation in operations:
        category = next(
            (category for category, names in CATEGORIES.items() if operation.name in names),
            NOT_COUNTED,
        )
        result[category][operation.name] += 1
    return {category: dict(sorted(counter.items())) for category, counter in result.items()}


def describe(operations: dict[str, int]) -> str:
    """`noteins 3, notedel 2`, the most frequent first, or `none`."""
    if not operations:
        return "none"
    ordered = sorted(operations.items(), key=lambda item: (-item[1], item[0]))
    return ", ".join(f"{name} {count}" for name, count in ordered)
