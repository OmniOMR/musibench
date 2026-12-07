"""The report support of SER (docs/metrics/ser.md#in-the-report); the values are in the
reference tests."""

from pathlib import Path

from musibench.metrics.base import Alignment
from musibench.metrics.ser import SerKern, SerLmx, align, edit_diagnostics
from musibench.report.sections.cards import alignment

GOLD = ["measure", "clef:G2", "C4", "quarter", "D4", "quarter"]
PREDICTED = ["measure", "clef:G2", "C4", "half", "quarter", "staccato"]


def test_an_alignment_is_one_cheapest_edit_script() -> None:
    pairs = align(GOLD, PREDICTED)

    assert [gold for gold, _ in pairs if gold is not None] == GOLD
    assert [predicted for _, predicted in pairs if predicted is not None] == PREDICTED
    edits = sum(1 for gold, predicted in pairs if gold != predicted)
    assert edits == 3  # the distance
    assert pairs[:3] == (("measure", "measure"), ("clef:G2", "clef:G2"), ("C4", "C4"))


def test_the_diagnostics_count_the_edited_tokens() -> None:
    diagnostics = edit_diagnostics(GOLD, PREDICTED)

    assert diagnostics["gold"] == {"measure": 1, "clef:G2": 1, "C4": 1, "quarter": 2, "D4": 1}
    edited = sum(sum(diagnostics[name].values()) for name in ("substituted", "deleted", "inserted"))
    assert edited == 3
    assert edit_diagnostics(GOLD, []) == {
        "gold": diagnostics["gold"],
        "substituted": {},
        "deleted": diagnostics["gold"],
        "inserted": {},
    }


def test_the_analysis_lists_the_most_edited_tokens() -> None:
    [table] = SerLmx().analyze(
        [edit_diagnostics(GOLD, PREDICTED), edit_diagnostics(["C4", "quarter"], [])]
    )

    rows = {row[0]: row for row in table.rows}
    assert rows["C4"] == ("C4", 2, 0, 1, 0, 50.0)
    assert table.columns[0] == "token"


def test_the_card_shows_the_alignment(tmp_path: Path) -> None:
    gold = tmp_path / "transcription.krn"
    gold.write_text("**kern\n*clefG2\n4c\n4d\n*-\n", encoding="utf-8")
    predicted = tmp_path / "predicted.krn"
    predicted.write_text("*clefG2\n4c\n4e\n*-\n", encoding="utf-8")

    view = SerKern().render_sample(gold, predicted, None)

    [figure] = view.figures
    assert isinstance(figure, Alignment)
    assert view.lines == ("edits: 1 substituted, 0 deleted, 0 inserted, of 7 gold tokens",)
    html = alignment(figure)
    assert '<span class="pair substituted"><span class="gold">4d</span>' in html
    assert html.count('class="pair equal"') == 6
