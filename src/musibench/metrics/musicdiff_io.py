"""Parsing scores for `musicdiff`, shared by OMR-NED and the CollabScore edit rates.

This follows `musicdiff._diff_omr_ned_metrics` of `musicdiff` 6.0, which is what
its `diff_ml_training` evaluation calls (docs/metrics/omr-ned.md): music21 with
converter21 registered, `forceSource=True`, syntax errors accepted in the
predicted file but not in the gold, and only the first score of an opus.

Where `musicdiff` quietly turns a file it cannot parse into an empty score,
these functions raise, so that the metric can report it: an unreadable
prediction is a failure of the model, and an unreadable gold is skipped.
"""

from pathlib import Path
from typing import Any

from .base import GoldUnusable, PredictionUnreadable

_registered = False


def ensure_converter21() -> None:
    """Registers converter21's MEI and Humdrum readers with music21, once per process."""
    global _registered
    if not _registered:
        import converter21

        converter21.register()
        _registered = True


def parse_predicted(path: Path) -> Any:
    """The predicted score as a `music21.stream.Score`, or `PredictionUnreadable`."""
    try:
        return _parse(path, accept_syntax_errors=True)
    except Exception as error:
        raise PredictionUnreadable(describe(error)) from error


def parse_gold(path: Path) -> Any:
    """The gold score as a `music21.stream.Score`, or `GoldUnusable`."""
    try:
        return _parse(path, accept_syntax_errors=False)
    except Exception as error:
        raise GoldUnusable(f"the gold file cannot be parsed: {describe(error)}") from error


def empty_score() -> Any:
    """What `musicdiff` compares with when the predicted file cannot be parsed."""
    import music21 as m21

    return m21.stream.Score()


def marked_musicxml(score: Any) -> str:
    """A score marked by `Visualization.mark_diffs`, as MusicXML to render.

    The colors of the marked objects are kept. The text labels that
    `mark_diffs` adds (red words, e.g. *changed pitch*) are removed: several
    of them stack above one note and push the staff off the rendered image.
    """
    import xml.etree.ElementTree as ET

    from music21.musicxml.m21ToXml import GeneralObjectExporter

    root = ET.fromstring(GeneralObjectExporter(score).parse())
    for measure in root.iter("measure"):
        for direction in measure.findall("direction"):
            words = list(direction.iter("words"))
            if words and all(word.get("color") == MARK_COLOR for word in words):
                measure.remove(direction)
    return ET.tostring(root, encoding="unicode")


MARK_COLOR = "#FF0000"
"""How music21 writes the `red` that `musicdiff` marks with."""


def _parse(path: Path, accept_syntax_errors: bool) -> Any:
    import music21 as m21

    ensure_converter21()
    score = m21.converter.parse(path, forceSource=True, acceptSyntaxErrors=accept_syntax_errors)
    if isinstance(score, m21.stream.Opus):
        # as musicdiff does for ML training, only the first score is compared
        score = score.scores[0]
    if not isinstance(score, m21.stream.Score):
        raise ValueError(f"music21 read a {type(score).__name__}, not a score")
    return score


def describe(error: Exception) -> str:
    """The exception's type and message, on one line where possible."""
    message = str(error).strip() or "(no message)"
    return f"{type(error).__name__}: {message}"
