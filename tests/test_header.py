"""Tests for the invisible header normalization (docs/invisible-header-normalization.md).

The scores are made up: one measure per part, a header and a few notes. A
staff of a manuscript without a drawn clef has an invisible F4 clef in the
gold, and the model, which cannot see it, writes an invisible G2 clef and the
notes where they are on the staff lines.
"""

import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from musibench.evaluation.header import Refusal, normalize, normalize_sample

INVISIBLE = ' print-object="no"'


def part(header: str, notes: str, *, staves: int = 1, part_id: str = "P1") -> str:
    staves_element = f"<staves>{staves}</staves>" if staves > 1 else ""
    return (
        f'<part id="{part_id}"><measure number="1">'
        f"<attributes><divisions>1</divisions>{header}{staves_element}</attributes>"
        f"{notes}</measure></part>"
    )


def score(*parts: str) -> ET.Element:
    part_list = "".join(f'<score-part id="P{n}"/>' for n in range(1, len(parts) + 1))
    return ET.fromstring(
        f'<score-partwise version="4.0"><part-list>{part_list}</part-list>{"".join(parts)}'
        "</score-partwise>"
    )


def clef(sign: str, line: int, visible: bool = False, staff: int | None = None) -> str:
    number = f' number="{staff}"' if staff is not None else ""
    hidden = "" if visible else INVISIBLE
    return f"<clef{number}{hidden}><sign>{sign}</sign><line>{line}</line></clef>"


def key(fifths: int, visible: bool = False) -> str:
    return f"<key{'' if visible else INVISIBLE}><fifths>{fifths}</fifths></key>"


def time(beats: int, beat_type: int, visible: bool = False) -> str:
    hidden = "" if visible else INVISIBLE
    return f"<time{hidden}><beats>{beats}</beats><beat-type>{beat_type}</beat-type></time>"


def note(step: str, octave: int, alter: int = 0, staff: int | None = None) -> str:
    alter_element = f"<alter>{alter}</alter>" if alter else ""
    staff_element = f"<staff>{staff}</staff>" if staff is not None else ""
    return (
        f"<note><pitch><step>{step}</step>{alter_element}<octave>{octave}</octave></pitch>"
        f"<duration>4</duration><type>whole</type>{staff_element}</note>"
    )


def pitches(element: ET.Element) -> list[str]:
    """`F#3` for each note."""
    names = []
    for pitch in element.iter("pitch"):
        alter = int(pitch.findtext("alter", "0"))
        names.append(
            f"{pitch.findtext('step')}{'#' * alter or 'b' * -alter}{pitch.findtext('octave')}"
        )
    return names


def header_of(element: ET.Element) -> list[str]:
    attributes = element.find("part/measure/attributes")
    assert attributes is not None
    return [
        ET.tostring(child, encoding="unicode") for child in attributes if child.tag != "divisions"
    ]


# === the rule ===


def test_an_invisible_clef_is_rewritten_and_the_notes_keep_their_staff_lines() -> None:
    gold = score(part(clef("F", 4), note("A", 3)))
    # the third staff line: B4 under a G2 clef, D3 under an F4 clef
    predicted = score(part(clef("G", 2), note("B", 4) + note("E", 4)))

    changes = normalize(gold, predicted)

    assert changes == {"clef": {"1": "G2 → F4"}}
    assert pitches(predicted) == ["D3", "G2"]
    assert header_of(predicted) == ['<clef print-object="no"><sign>F</sign><line>4</line></clef>']


def test_an_invisible_key_is_rewritten_and_the_alterations_follow() -> None:
    gold = score(part(key(2) + clef("G", 2), note("F", 4, alter=1)))
    # a key of 0 counts as invisible even without print-object="no"
    predicted = score(part(key(0, visible=True) + clef("G", 2), note("F", 4) + note("D", 4)))

    changes = normalize(gold, predicted)

    assert changes == {"key": "0 → +2"}
    assert pitches(predicted) == ["F#4", "D4"]


def test_the_header_of_the_fixture_staff() -> None:
    gold = score(part(key(2) + time(4, 4, visible=True) + clef("F", 4), note("F", 3, alter=1)))
    predicted = score(part(clef("G", 2), note("D", 5)))

    assert normalize(gold, predicted) == {"clef": {"1": "G2 → F4"}, "key": "0 → +2"}
    assert pitches(predicted) == ["F#3"]


def test_a_missing_clef_is_an_invisible_g2_clef() -> None:
    gold = score(part(key(0), note("B", 4)))
    predicted = score(part(clef("F", 4), note("D", 3)))

    assert normalize(gold, predicted) == {"clef": {"1": "F4 → G2"}}
    assert pitches(predicted) == ["B4"]


@pytest.mark.parametrize(
    ("gold_clef", "predicted_clef"),
    [
        pytest.param(clef("F", 4, visible=True), clef("G", 2), id="visible in the gold"),
        pytest.param(clef("F", 4), clef("G", 2, visible=True), id="visible in the prediction"),
        pytest.param(clef("G", 2), clef("G", 2), id="the same"),
    ],
)
def test_other_clefs_are_left_alone(gold_clef: str, predicted_clef: str) -> None:
    gold = score(part(gold_clef, note("A", 3)))
    predicted = score(part(predicted_clef, note("B", 4)))
    before = ET.tostring(predicted)

    assert normalize(gold, predicted) == {}
    assert ET.tostring(predicted) == before


def test_a_visible_key_is_left_alone() -> None:
    gold = score(part(key(2) + clef("G", 2), note("F", 4, alter=1)))
    predicted = score(part(key(-1, visible=True) + clef("G", 2), note("F", 4)))

    assert normalize(gold, predicted) == {}
    assert pitches(predicted) == ["F4"]


def test_an_invisible_time_signature_is_added_removed_or_replaced() -> None:
    gold = score(part(time(3, 4) + clef("G", 2), note("C", 5)))
    predicted = score(part(clef("G", 2), note("C", 5)))

    assert normalize(gold, predicted) == {"time": "none → 3/4"}
    assert '<time print-object="no"><beats>3</beats><beat-type>4</beat-type></time>' in (
        header_of(predicted)
    )

    gold = score(part(clef("G", 2), note("C", 5)))
    assert normalize(gold, predicted) == {"time": "3/4 → none"}
    assert not any(element.startswith("<time") for element in header_of(predicted))


def test_the_clefs_of_a_grandstaff_are_normalized_staff_by_staff() -> None:
    gold = score(
        part(
            clef("C", 3, staff=1) + clef("F", 4, visible=True, staff=2),
            note("C", 4, staff=1),
            staves=2,
        )
    )
    # the prediction has no clef for the lower staff: an invisible F4, which the gold's is not
    predicted = score(part(clef("G", 2, staff=1), note("B", 4, staff=1), staves=2))

    assert normalize(gold, predicted) == {"clef": {"1": "G2 → C3"}}
    assert pitches(predicted) == ["C4"]


def test_the_missing_clefs_of_a_grandstaff_are_g2_and_f4() -> None:
    # the lower staff of a gold grandstaff without clefs is read with an F4 clef
    gold = score(part(key(0), note("B", 4, staff=1) + note("D", 3, staff=2), staves=2))
    predicted = score(
        part(
            clef("G", 2, staff=1) + clef("G", 2, staff=2),
            note("B", 4, staff=1) + note("B", 4, staff=2),
            staves=2,
        )
    )

    assert normalize(gold, predicted) == {"clef": {"2": "G2 → F4"}}
    assert pitches(predicted) == ["B4", "D3"]


def test_a_missing_lower_clef_of_a_predicted_grandstaff_is_f4() -> None:
    gold = score(
        part(clef("G", 2, staff=1) + clef("C", 4, staff=2), note("B", 4, staff=2), staves=2)
    )
    # the middle line: D3 under an F4 clef, A3 under a C4 clef
    predicted = score(part(clef("G", 2, staff=1), note("D", 3, staff=2), staves=2))

    assert normalize(gold, predicted) == {"clef": {"2": "F4 → C4"}}
    assert pitches(predicted) == ["A3"]


def test_several_parts_are_paired_in_order() -> None:
    gold = score(
        part(clef("G", 2), note("B", 4)),
        part(clef("F", 4), note("D", 3), part_id="P2"),
    )
    predicted = score(
        part(clef("G", 2), note("B", 4)),
        part(clef("G", 2) + key(0), note("B", 4), part_id="P2"),
    )

    assert normalize(gold, predicted) == {"clef": {"2/1": "G2 → F4"}}
    assert pitches(predicted) == ["B4", "D3"]


def test_per_staff_keys_of_the_gold_count_when_they_agree() -> None:
    keys = '<key number="1" print-object="no"><fifths>-1</fifths></key>'
    keys += '<key number="2" print-object="no"><fifths>-1</fifths></key>'
    gold = score(
        part(keys + clef("G", 2, staff=1) + clef("F", 4, staff=2), note("B", 4, -1), staves=2)
    )
    predicted = score(part(clef("G", 2, staff=1) + clef("F", 4, staff=2), note("B", 4), staves=2))

    assert normalize(gold, predicted) == {"key": "0 → -1"}
    assert pitches(predicted) == ["Bb4"]


@pytest.mark.parametrize(
    ("gold", "predicted", "message"),
    [
        pytest.param(
            score(part(clef("F", 4), note("A", 3))),
            score(part(clef("G", 2), note("B", 4)), part(clef("G", 2), note("B", 4), part_id="P2")),
            "the gold has 1 parts and the prediction 2",
            id="parts",
        ),
        pytest.param(
            score(part(clef("F", 4), note("A", 3))),
            score(part(clef("G", 2, staff=1) + clef("F", 4, staff=2), note("B", 4), staves=2)),
            "the gold has 1 staves in part 1 and the prediction 2",
            id="staves",
        ),
        pytest.param(
            score(part(clef("F", 4), note("A", 3))),
            score(
                '<part id="P1"><measure number="1"><attributes><divisions>1</divisions>'
                f"{clef('G', 2)}</attributes>{note('B', 4)}</measure>"
                f'<measure number="2"><attributes>{clef("C", 3)}</attributes>{note("B", 4)}'
                "</measure></part>"
            ),
            "invisible clef",
            id="an invisible clef after the header",
        ),
    ],
)
def test_a_refused_sample_is_left_as_it_is(
    gold: ET.Element, predicted: ET.Element, message: str
) -> None:
    before = ET.tostring(predicted)

    with pytest.raises(Refusal, match=message):
        normalize(gold, predicted)
    assert ET.tostring(predicted) == before


# === one sample, with its files ===


def write(path: Path, element: ET.Element) -> Path:
    path.write_text(ET.tostring(element, encoding="unicode"), encoding="utf-8")
    return path


def test_a_normalized_sample_writes_its_file(tmp_path: Path) -> None:
    gold = write(tmp_path / "gold.musicxml", score(part(clef("F", 4), note("A", 3))))
    predicted = write(tmp_path / "predicted.musicxml", score(part(clef("G", 2), note("B", 4))))
    output = tmp_path / "pages" / "page" / "Staves" / "1" / "transcription.musicxml"

    outcome = normalize_sample(gold, predicted, output)

    assert (outcome.status, outcome.reason, outcome.error) == ("ok", None, None)
    assert outcome.changes == {"clef": {"1": "G2 → F4"}}
    assert outcome.state == {
        "clef": 1,
        "key": 0,
        "time": 0,
        "normalized": 1,
        "refused": 0,
        "samples": 1,
    }
    assert pitches(ET.parse(output).getroot()) == ["D3"]


def test_an_unchanged_sample_removes_a_stale_file(tmp_path: Path) -> None:
    gold = write(tmp_path / "gold.musicxml", score(part(clef("G", 2), note("B", 4))))
    predicted = write(tmp_path / "predicted.musicxml", score(part(clef("G", 2), note("B", 4))))
    output = tmp_path / "normalized.musicxml"
    output.write_text("from an earlier evaluation")

    outcome = normalize_sample(gold, predicted, output)

    assert outcome.status == "ok" and outcome.changes is None
    assert outcome.state is not None and outcome.state["normalized"] == 0
    assert not output.exists()


def test_samples_that_cannot_be_normalized(tmp_path: Path) -> None:
    gold = write(tmp_path / "gold.musicxml", score(part(clef("F", 4), note("A", 3))))
    output = tmp_path / "normalized.musicxml"

    missing = normalize_sample(gold, None, output)
    assert (missing.status, missing.reason) == ("failed", "missing file")

    not_xml = tmp_path / "not.musicxml"
    not_xml.write_text("not xml at all")
    unreadable = normalize_sample(gold, not_xml, output)
    assert (unreadable.status, unreadable.reason) == ("failed", "cannot parse")

    two_parts = score(
        part(clef("G", 2), note("B", 4)), part(clef("G", 2), note("B", 4), part_id="P2")
    )
    refused = normalize_sample(gold, write(tmp_path / "two.musicxml", two_parts), output)
    assert (refused.status, refused.error) == ("ok", "the gold has 1 parts and the prediction 2")
    assert refused.state is not None and refused.state["refused"] == 1

    no_gold = normalize_sample(not_xml, not_xml, output)
    assert (no_gold.status, no_gold.reason) == ("skipped", "gold not usable")
    assert not output.exists()
