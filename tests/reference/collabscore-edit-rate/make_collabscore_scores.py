"""Writes the gold and predicted scores of the CollabScore edit rates reference test.

The scores are made up, with the helpers of the OMR-NED reference
(`../omr-ned/make_omr_ned_scores.py`), so that the test data is ours to license. Each
pair targets one thing the edit rates count in their own way. Run from the
repository root, then `compute_collabscore_reference.py` to compute the expected values:

    .venv/bin/python tests/reference/collabscore-edit-rate/make_collabscore_scores.py
    .venv/bin/python tests/reference/collabscore-edit-rate/compute_collabscore_reference.py PATH
"""

import importlib.util
import shutil
from pathlib import Path
from types import ModuleType

import converter21
import music21 as m21

HERE = Path(__file__).parent


def omr_ned_helpers() -> ModuleType:
    path = HERE.parent / "omr-ned" / "make_omr_ned_scores.py"
    spec = importlib.util.spec_from_file_location("omr_ned_make_scores", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


helpers = omr_ned_helpers()
score, replace, MELODY, BASS, WORDS = (
    helpers.score,
    helpers.replace,
    helpers.MELODY,
    helpers.BASS,
    helpers.WORDS,
)
musicxml, mei, text, KERN = helpers.musicxml, helpers.mei, helpers.text, helpers.KERN


def with_context(
    value: m21.stream.Score,
    clef: m21.clef.Clef | None = None,
    key: int | None = None,
    time: str | None = None,
) -> m21.stream.Score:
    """The score with another clef, key or time signature in the first bar of its first part."""
    first = value.parts[0].getElementsByClass(m21.stream.Measure)[0]
    for kind, replacement in (
        (m21.clef.Clef, clef),
        (m21.key.KeySignature, None if key is None else m21.key.KeySignature(key)),
        (m21.meter.TimeSignature, None if time is None else m21.meter.TimeSignature(time)),
    ):
        if replacement is not None:
            [old] = first.getElementsByClass(kind)
            first.replace(old, replacement)
    return value


def with_chord(value: m21.stream.Score) -> m21.stream.Score:
    """The first note of the first part as a chord C4-E4-G4, which counts as one note."""
    first = value.parts[0].getElementsByClass(m21.stream.Measure)[0]
    note = first.notes[0]
    first.replace(note, m21.chord.Chord(["C4", "E4", "G4"], quarterLength=note.quarterLength))
    return value


DOUBLED = [bar + bar for bar in MELODY]
"""Every bar twice as long: more predicted notes than gold ones."""

PAIRS = [
    # name, gold file, gold, predicted file, predicted
    ("identical", "transcription.musicxml", musicxml(score(MELODY)), "transcription.musicxml",
     musicxml(score(MELODY))),
    # a wrong pitch is a deleted and an inserted note
    ("wrong-pitch", "transcription.musicxml", musicxml(score(MELODY)), "transcription.musicxml",
     musicxml(score(replace(MELODY, 0, 2, ("G4", 1))))),
    ("wrong-accidental", "transcription.musicxml", musicxml(score(MELODY)),
     "transcription.musicxml", musicxml(score(replace(MELODY, 0, 2, ("E-4", 1))))),
    ("wrong-duration", "transcription.musicxml", musicxml(score(MELODY)), "transcription.musicxml",
     musicxml(score(replace(MELODY, 1, 0, ("G4", 1))))),
    # a missing bar is one insbar/delbar, which no category counts
    ("missing-bar", "transcription.musicxml", musicxml(score(MELODY)), "transcription.musicxml",
     musicxml(score(MELODY[:3]))),
    # more operations than gold notes: over 100 %
    ("extra-notes", "transcription.musicxml", musicxml(score(MELODY[:1])),
     "transcription.musicxml", musicxml(score([[("D5", 0.25)] * 16]))),
    ("chord", "transcription.musicxml", musicxml(with_chord(score(MELODY))),
     "transcription.musicxml", musicxml(score(MELODY))),
    ("wrong-clef", "transcription.musicxml", musicxml(score(MELODY)), "transcription.musicxml",
     musicxml(with_context(score(MELODY), clef=m21.clef.AltoClef()))),
    ("wrong-key", "transcription.musicxml", musicxml(score(MELODY)), "transcription.musicxml",
     musicxml(with_context(score(MELODY), key=-2))),
    ("wrong-time", "transcription.musicxml", musicxml(score(MELODY)), "transcription.musicxml",
     musicxml(with_context(score(MELODY), time="2/2"))),
    ("lyrics", "transcription.musicxml", musicxml(score(MELODY, lyrics=WORDS)),
     "transcription.musicxml",
     musicxml(score(MELODY, lyrics=WORDS[:4] + ["twinkle"] + WORDS[5:8]))),
    # gold without lyrics, prediction with: no CS-lyrics value, but operations
    ("invented-lyrics", "transcription.musicxml", musicxml(score(MELODY)),
     "transcription.musicxml", musicxml(score(MELODY, lyrics=WORDS[:3]))),
    ("piano", "transcription.musicxml", musicxml(score(MELODY, BASS, clefs=("treble", "bass"))),
     "transcription.musicxml",
     musicxml(score(MELODY, replace(BASS, 2, 1, ("G3", 2)), clefs=("treble", "bass")))),
    ("not-xml", "transcription.musicxml", musicxml(score(MELODY)), "transcription.musicxml",
     text("<score-partwise><part id='P1'><measure>")),
    ("mei-gold", "transcription.mei", mei(score(MELODY)), "transcription.musicxml",
     musicxml(score(replace(MELODY, 3, 0, ("C5", 2))))),
    ("kern-gold", "transcription.krn", text(KERN), "transcription.musicxml",
     musicxml(score(MELODY[:2]))),
]  # fmt: skip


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
