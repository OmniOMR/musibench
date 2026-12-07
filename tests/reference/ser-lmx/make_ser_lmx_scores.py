"""Writes the gold MusicXML and predicted LMX of the SER for LMX reference test.

The gold scores are made up here, so that the test data is ours to license.
The predictions are LMX as a model writes it: the gold's own tokens with
deliberate edits. Run from the repository root, then
`compute_ser_lmx_reference.py` to compute the expected values:

    .venv/bin/python tests/reference/ser-lmx/make_ser_lmx_scores.py
    .venv/bin/python tests/reference/ser-lmx/compute_ser_lmx_reference.py ZEUS OLIMPIC
"""

import io
import re
import shutil
import tempfile
from fractions import Fraction
from pathlib import Path

import music21 as m21
from lmx.musicxml.io.read_musicxml_tree_from_file import read_musicxml_tree_from_file
from lmx.musicxml.omitted_staff_header.normalize_invisible_header_clef import (
    normalize_invisible_header_clef,
)
from lmx.musicxml.omitted_staff_header.normalize_invisible_key_signature import (
    normalize_invisible_key_signature,
)
from lmx.musicxml.pitch.Clef import G_CLEF
from lmx.tokenization.Encoder import Encoder

HERE = Path(__file__).parent

Bar = list[tuple[str, float | Fraction]]
"""Notes and rests of a bar: (`C4`, 1.0) or (`rest`, 2.0)."""

MELODY: list[Bar] = [
    [("C4", 1), ("D4", 1), ("E4", 1), ("F4", 1)],
    [("G4", 2), ("G4", 2)],
    [("A4", 0.5), ("A4", 0.5), ("B4", 1), ("rest", 1), ("C5", 1)],
    [("C5", 4)],
]
TRIPLETS: list[Bar] = [[("C5", Fraction(1, 3))] * 3 + [("E5", 1), ("G5", 2)]]


def musicxml(*staves: list[Bar], parts: int = 1) -> str:
    """A score of `parts` equal parts, each a staff or a grandstaff of `staves`."""
    score = m21.stream.Score()
    for _ in range(parts):
        if len(staves) == 1:
            score.append(part(staves[0], m21.clef.TrebleClef()))
        else:
            # PartStaff, so that music21 writes one part with two staves
            treble = part(staves[0], m21.clef.TrebleClef(), m21.stream.PartStaff)
            bass = part(staves[1], m21.clef.BassClef(), m21.stream.PartStaff)
            score.append(treble)
            score.append(bass)
            score.insert(0, m21.layout.StaffGroup([treble, bass], symbol="brace"))
    with tempfile.TemporaryDirectory() as temporary:
        path = Path(temporary) / "score.musicxml"
        score.write("musicxml", fp=path)
        return path.read_text(encoding="utf-8")


def part(
    bars: list[Bar],
    clef: m21.clef.Clef,
    kind: type[m21.stream.Part] = m21.stream.Part,
) -> m21.stream.Part:
    result = kind()
    for number, bar in enumerate(bars, start=1):
        measure = m21.stream.Measure(number=number)
        if number == 1:
            measure.append(clef)
            measure.append(m21.key.KeySignature(0))
            measure.append(m21.meter.TimeSignature("4/4"))
        for pitch, length in bar:
            if pitch == "rest":
                measure.append(m21.note.Rest(quarterLength=length))
            else:
                measure.append(m21.note.Note(pitch, quarterLength=length))
        result.append(measure)
    return result


def invisible(xml: str, clef: str | None = None, fifths: int | None = None) -> str:
    """The first clef (and key signature) of the score made invisible, and changed."""
    if clef is not None:
        sign, line = clef[0], clef[1]
        xml = re.sub(
            r"<clef>\s*<sign>\w</sign>\s*<line>\d</line>\s*</clef>",
            f'<clef print-object="no"><sign>{sign}</sign><line>{line}</line></clef>',
            xml,
            count=1,
        )
    if fifths is not None:
        xml = re.sub(
            r"<key>\s*<fifths>-?\d+</fifths>\s*</key>",
            f'<key print-object="no"><fifths>{fifths}</fifths></key>',
            xml,
            count=1,
        )
    return xml


def invisible_mid_part_clef(xml: str) -> str:
    """An invisible clef change in the third bar, which the LMX functions refuse."""
    return re.sub(
        r'(<measure[^>]*number="3"[^>]*>)',
        r'\1<attributes><clef print-object="no"><sign>F</sign><line>4</line></clef></attributes>',
        xml,
        count=1,
    )


def lmx(xml: str, placeholder: bool = False) -> list[str]:
    """The tokens of a one-part score; with `placeholder`, as a staff-level model sees it.

    Such a model cannot see an invisible clef or key signature: it writes an
    invisible G2 clef and key 0, with the notes where they are on the staff.
    """
    with tempfile.TemporaryDirectory() as temporary:
        path = Path(temporary) / "score.musicxml"
        path.write_text(xml, encoding="utf-8")
        [element] = read_musicxml_tree_from_file(path).findall("part")
    if placeholder:
        element = normalize_invisible_header_clef(
            element, G_CLEF, when_clef_visible="dont-normalize"
        )
        element = normalize_invisible_key_signature(element, 0, when_key_visible="dont-normalize")
    encoder = Encoder(errout=io.StringIO())
    encoder.process_part(element)
    return list(encoder.output_tokens)


def edited(tokens: list[str]) -> list[str]:
    """A wrong pitch, a missing token and two extra ones."""
    result = list(tokens)
    result[result.index("E4")] = "E5"
    del result[result.index("quarter")]
    result[3:3] = ["staccato", "staccato"]
    return result


def without_tuplets(tokens: list[str]) -> list[str]:
    """As a model that writes the triplets as plain notes."""
    return [token for token in tokens if not token.startswith("tuplet") and token != "3in2"]


STAFF = musicxml(MELODY)
BASS: list[Bar] = [[("C3", 4)], [("G2", 4)], [("F2", 2), ("G2", 2)], [("C3", 4)]]
GRANDSTAFF = musicxml(MELODY, BASS)
WITH_TRIPLETS = musicxml(TRIPLETS + MELODY[1:])

F_CLEF_AND_KEY = invisible(STAFF, clef="F4", fifths=2)
C_CLEF = invisible(STAFF, clef="C3")
MID_PART_CLEF = invisible_mid_part_clef(invisible(STAFF, clef="G2"))

PAIRS: list[tuple[str, str, str | bytes]] = [
    # name, gold MusicXML, predicted LMX
    ("identical", STAFF, " ".join(lmx(STAFF))),
    ("edits", STAFF, " ".join(edited(lmx(STAFF)))),
    ("tuplets", WITH_TRIPLETS, " ".join(without_tuplets(lmx(WITH_TRIPLETS)))),
    ("too-much", STAFF, " ".join(lmx(STAFF) * 3)),
    ("empty-prediction", STAFF, ""),
    ("final-newline", STAFF, " ".join(lmx(STAFF)) + "\n"),
    ("invisible-f-clef-and-key", F_CLEF_AND_KEY, " ".join(lmx(F_CLEF_AND_KEY, placeholder=True))),
    ("invisible-c-clef", C_CLEF, " ".join(lmx(C_CLEF, placeholder=True))),
    # a model that read the clef the annotators knew, which LMX cannot mark invisible
    ("invisible-c-clef-read", C_CLEF, " ".join(lmx(C_CLEF))),
    ("grandstaff", GRANDSTAFF, " ".join(lmx(GRANDSTAFF))),
    ("invisible-grandstaff-key", invisible(GRANDSTAFF, fifths=-3), " ".join(lmx(GRANDSTAFF))),
    ("two-parts", musicxml(MELODY, parts=2), " ".join(lmx(STAFF))),
    ("invisible-mid-part-clef", MID_PART_CLEF, " ".join(lmx(STAFF))),
    ("not-utf8", STAFF, "measure clef:G2 C4 \xff quarter".encode("latin-1")),
]  # fmt: skip


def main() -> None:
    for folder in ("gold", "predicted"):
        shutil.rmtree(HERE / folder, ignore_errors=True)
    for name, gold, predicted in PAIRS:
        gold_path = HERE / "gold" / name / "transcription.musicxml"
        predicted_path = HERE / "predicted" / name / "transcription.lmx"
        gold_path.parent.mkdir(parents=True)
        predicted_path.parent.mkdir(parents=True)
        gold_path.write_text(gold, encoding="utf-8")
        if isinstance(predicted, bytes):
            predicted_path.write_bytes(predicted)
        else:
            predicted_path.write_text(predicted, encoding="utf-8")
    print(f"Written {len(PAIRS)} pairs into {HERE}")


if __name__ == "__main__":
    main()
