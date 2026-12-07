"""Writes the gold and predicted scores of the OMR-NED reference test.

The scores are made up here, so that the test data is ours to license. Each
pair targets something `musicdiff` handles in its own way. Run from the
repository root, then `compute_omr_ned_reference.py` to compute the expected values:

    .venv/bin/python tests/reference/omr-ned/make_omr_ned_scores.py
    .venv/bin/python tests/reference/omr-ned/compute_omr_ned_reference.py
"""

import shutil
from collections.abc import Callable
from pathlib import Path

import converter21
import music21 as m21

HERE = Path(__file__).parent

Bar = list[tuple[str, float]]
"""Notes and rests of a bar: (`C4`, 1.0) or (`rest`, 2.0)."""

MELODY: list[Bar] = [
    [("C4", 1), ("D4", 1), ("E4", 1), ("F4", 1)],
    [("G4", 2), ("G4", 2)],
    [("A4", 0.5), ("A4", 0.5), ("B4", 1), ("rest", 1), ("C5", 1)],
    [("C5", 4)],
]

WORDS = ["Twin", "kle", "twin", "kle", "lit", "tle", "star", "how", "I", "won"]


def score(
    *parts: list[Bar], lyrics: list[str] | None = None, clefs: tuple[str, ...] = ()
) -> m21.stream.Score:
    """A score in 4/4 and C major, one part per list of bars (two of them as a piano staff)."""
    result = m21.stream.Score()
    words = iter(lyrics or [])
    for index, bars in enumerate(parts):
        part = m21.stream.Part()
        for number, bar in enumerate(bars, start=1):
            measure = m21.stream.Measure(number=number)
            if number == 1:
                clef = clefs[index] if index < len(clefs) else "treble"
                measure.append(m21.clef.TrebleClef() if clef == "treble" else m21.clef.BassClef())
                measure.append(m21.key.KeySignature(0))
                measure.append(m21.meter.TimeSignature("4/4"))
            for pitch, length in bar:
                if pitch == "rest":
                    measure.append(m21.note.Rest(quarterLength=length))
                else:
                    note = m21.note.Note(pitch, quarterLength=length)
                    word = next(words, None)
                    if word is not None:
                        note.lyric = word
                    measure.append(note)
            part.append(measure)
        result.append(part)
    if len(parts) == 2:
        result.insert(0, m21.layout.StaffGroup(list(result.parts), symbol="brace"))
    return result


def replace(bars: list[Bar], bar: int, position: int, note: tuple[str, float]) -> list[Bar]:
    changed = [list(b) for b in bars]
    changed[bar][position] = note
    return changed


BASS: list[Bar] = [[("C3", 4)], [("G2", 4)], [("F2", 2), ("G2", 2)], [("C3", 4)]]

KERN = "**kern\n*clefG2\n*M4/4\n=1\n4c\n4d\n4e\n4f\n=2\n2g\n2g\n=3\n1a\n==\n*-\n"

# a spine split without its own spine, and no terminator: converter21 repairs it
BROKEN_KERN = "**kern\n*clefG2\n*M4/4\n=1\n4c\t4d\n4e\n4f\n=2\n2g\n2g\n=3\n1a\n==\n"

Writer = Callable[[Path], None]
"""Writes a score into the path it is given."""


def musicxml(value: m21.stream.Score) -> Writer:
    def write(path: Path) -> None:
        value.write("musicxml", fp=path)

    return write


def mei(value: m21.stream.Score) -> Writer:
    def write(path: Path) -> None:
        value.write("mei", fp=path)

    return write


def text(value: str) -> Writer:
    def write(path: Path) -> None:
        path.write_text(value, encoding="utf-8")

    return write


PAIRS: list[tuple[str, str, Writer, str, Writer]] = [
    # name, gold file, gold, predicted file, predicted
    (
        "identical",
        "transcription.musicxml",
        musicxml(score(MELODY)),
        "transcription.musicxml",
        musicxml(score(MELODY)),
    ),
    (
        "wrong-pitch",
        "transcription.musicxml",
        musicxml(score(MELODY)),
        "transcription.musicxml",
        musicxml(score(replace(MELODY, 0, 2, ("E-4", 1)))),
    ),
    (
        "wrong-duration",
        "transcription.musicxml",
        musicxml(score(MELODY)),
        "transcription.musicxml",
        musicxml(score(replace(MELODY, 1, 0, ("G4", 1)))),
    ),
    (
        "missing-bar",
        "transcription.musicxml",
        musicxml(score(MELODY)),
        "transcription.musicxml",
        musicxml(score(MELODY[:3])),
    ),
    (
        "lyrics",
        "transcription.musicxml",
        musicxml(score(MELODY, lyrics=WORDS)),
        "transcription.musicxml",
        musicxml(score(MELODY, lyrics=WORDS[:4] + ["twinkle"] + WORDS[5:8])),
    ),
    (
        "piano",
        "transcription.musicxml",
        musicxml(score(MELODY, BASS, clefs=("treble", "bass"))),
        "transcription.musicxml",
        musicxml(score(MELODY, replace(BASS, 2, 1, ("G3", 2)), clefs=("treble", "bass"))),
    ),
    (
        "unrelated",
        "transcription.musicxml",
        musicxml(score(MELODY)),
        "transcription.musicxml",
        musicxml(score(BASS, clefs=("bass",))),
    ),
    (
        "not-xml",
        "transcription.musicxml",
        musicxml(score(MELODY)),
        "transcription.musicxml",
        text("<score-partwise><part id='P1'><measure>"),
    ),
    (
        "unreadable-gold",
        "transcription.musicxml",
        text("<score-partwise><part id='P1'><measure>"),
        "transcription.musicxml",
        musicxml(score(MELODY)),
    ),
    (
        "empty-gold",
        "transcription.musicxml",
        musicxml(m21.stream.Score()),
        "transcription.musicxml",
        musicxml(score(MELODY)),
    ),
    ("kern-repaired", "transcription.krn", text(KERN), "transcription.krn", text(BROKEN_KERN)),
    (
        "mei-gold",
        "transcription.mei",
        mei(score(MELODY)),
        "transcription.musicxml",
        musicxml(score(replace(MELODY, 3, 0, ("C5", 2)))),
    ),
    (
        "kern-gold",
        "transcription.krn",
        text(KERN),
        "transcription.musicxml",
        musicxml(score(MELODY[:2])),
    ),
]


def main() -> None:
    converter21.register()
    for folder in ("gold", "predicted"):
        shutil.rmtree(HERE / folder, ignore_errors=True)
    for name, gold_file, gold, predicted_file, predicted in PAIRS:
        for folder, file_name, write in (
            ("gold", gold_file, gold),
            ("predicted", predicted_file, predicted),
        ):
            path = HERE / folder / name / file_name
            path.parent.mkdir(parents=True)
            write(path)
    print(f"Written {len(PAIRS)} pairs into {HERE}")


if __name__ == "__main__":
    main()
