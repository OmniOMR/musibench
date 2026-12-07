"""TEDn, the normalized tree edit distance of OLiMPiC (docs/metrics/tedn.md).

The distance is OLiMPiC's own `TEDn`, vendored in `vendor/olimpic/`. Both
parts are prepared as OLiMPiC's `TEDn_lmx_xml` prepares the gold: the
document is canonicalized, its single `<part>` taken, and its durations
written as fractions of a quarter note. The reference test in
`tests/reference/tedn/` checks the costs against `TEDn_lmx_xml` itself.
"""

import xml.etree.ElementTree as ET
from pathlib import Path
from typing import ClassVar, Literal

from .base import (
    Diagnostics,
    GoldUnusable,
    PredictionUnreadable,
    State,
    SumMetric,
    ValueSpec,
    ratio,
)

MAX_GOLD_ELEMENTS = 2500
"""The largest gold part TEDn compares, by its number of elements (docs/metrics/tedn.md).

Time and memory grow faster than quadratically: 2314 elements take 70 s and
7 GB, 3119 take 225 s and 18 GB.
"""


class Tedn(SumMetric):
    NAME: ClassVar[str] = "tedn"
    VERSION: ClassVar[str] = "1.0.0"
    KIND: ClassVar[Literal["comparison", "introspection"]] = "comparison"
    GOLD_FILES: ClassVar[tuple[str, ...]] = ("transcription.musicxml",)
    PREDICTED_FILES: ClassVar[tuple[str, ...]] = ("transcription.musicxml",)
    VALUES: ClassVar[tuple[ValueSpec, ...]] = (ValueSpec("TEDn", "TEDn", "fraction", "lower"),)
    DESCRIPTION: ClassVar[str] = (
        "Tree edit distance between the predicted and the gold MusicXML part, with notes "
        "flattened, divided by the cost of building the gold part; as in OLiMPiC."
    )
    SIZE_DESCRIPTION: ClassVar[str] = "cost of building the gold part from an empty one"
    DEPENDENCIES: ClassVar[tuple[str, ...]] = ("zss", "levenshtein")

    def evaluate_sample(self, gold: Path, pred: Path | None) -> tuple[State, Diagnostics | None]:
        from .vendor.olimpic.TEDn import TEDn

        gold_part = prepare(gold, GoldUnusable, "the gold ")
        elements = sum(1 for _ in gold_part.iter())
        if elements > MAX_GOLD_ELEMENTS:
            raise GoldUnusable(
                f"the gold part has {elements} elements, and TEDn compares at most "
                f"{MAX_GOLD_ELEMENTS} (docs/metrics/tedn.md#limitations)"
            )
        # a missing prediction is an empty part, as OLiMPiC pretends when it cannot
        # delinearize one
        predicted_part = (
            ET.Element("part")
            if pred is None
            else prepare(pred, PredictionUnreadable, "the prediction ")
        )
        result = TEDn(predicted_part, gold_part)
        state = {"edit_cost": result.edit_cost, "gold_cost": result.gold_cost}
        return state, {"seconds": round(result.evaluation_time_seconds, 3)}

    def finalize(self, state: State) -> dict[str, float | None]:
        return {"TEDn": ratio(state["edit_cost"], state["gold_cost"])}

    def size(self, state: State) -> float:
        return float(state["gold_cost"])


def prepare(path: Path, error: type[Exception], side: str) -> ET.Element:
    """The single part of a MusicXML file, canonicalized, with fractional durations.

    Raises `error` (`GoldUnusable` or `PredictionUnreadable`) where OLiMPiC's
    preparation of the gold fails.
    """
    from .vendor.olimpic.actual_durations_to_fractional import actual_durations_to_fractional

    try:
        text = path.read_text(encoding="utf-8")
        root = ET.fromstring(ET.canonicalize(text, strip_text=True))
    except (OSError, UnicodeDecodeError, ET.ParseError) as problem:
        raise error(f"{side}cannot be parsed: {describe(problem)}") from problem
    if root.tag != "score-partwise":
        raise error(f"{side}is a <{root.tag}>, and TEDn compares a <score-partwise>")
    parts = root.findall("part")
    if len(parts) != 1:
        raise error(f"{side}has {len(parts)} parts, and TEDn compares one")
    try:
        actual_durations_to_fractional(parts[0])
    except Exception as problem:
        # a duration before any <divisions>, or one that is not a number
        raise error(f"{side}has durations TEDn cannot read: {describe(problem)}") from problem
    return parts[0]


def describe(error: Exception) -> str:
    message = str(error).strip() or "(no message)"
    return f"{type(error).__name__}: {message}"
