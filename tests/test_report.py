"""Tests for the report (docs/report-structure.md).

The end-to-end tests evaluate a staff-level prediction of the fixture dataset
and build its report without MuseScore and Chromium. Its samples are page-a/1
(a copy of the gold), page-a/2 (not XML, with an error in execution.json),
page-b/1 (written as a model does that cannot see the invisible header of the
gold) and page-b/2 (no gold). One test renders with MuseScore, when it is
installed.
"""

import shutil
import uuid
from html.parser import HTMLParser
from pathlib import Path

import pytest
from conftest import DATA, FIXTURE_DATASET, manifest_data, write_prediction

from musibench.evaluation.evaluate import evaluate
from musibench.metrics.base import ValueSpec
from musibench.prediction.folder import Execution, PredictionFolder
from musibench.report.build import BuiltReport, build_report
from musibench.report.charts import MAX_BARS, Bar, bucket
from musibench.report.common import limit_rows, nice_ceiling, short_page
from musibench.report.html import el, raw
from musibench.report.rendering import render_scores
from musibench.report.tools import find_musescore
from musibench.samples import SampleId
from musibench.workspace import Workspace

GOLD = DATA / "datasets" / FIXTURE_DATASET
REPOSITORY = Path(__file__).parent.parent

STAFF_MODEL_OUTPUT = """<?xml version="1.0" encoding="UTF-8"?>
<score-partwise version="4.0">
  <part-list><score-part id="P1"><part-name>Music</part-name></score-part></part-list>
  <part id="P1">
    <measure number="1">
      <attributes>
        <divisions>1</divisions>
        <time><beats>4</beats><beat-type>4</beat-type></time>
        <clef print-object="no"><sign>G</sign><line>2</line></clef>
      </attributes>
      <note><pitch><step>D</step><octave>5</octave></pitch><duration>4</duration><type>whole</type></note>
    </measure>
  </part>
</score-partwise>
"""


@pytest.fixture
def without_tools(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MUSESCORE", "none")
    monkeypatch.setenv("CHROMIUM", "none")


@pytest.fixture
def prediction(workspace: Workspace) -> PredictionFolder:
    folder = PredictionFolder(
        write_prediction(workspace, manifest_data(subdivision_level="Staves"))
    )
    pages = folder.pages_path
    for sample in ("page-a/Staves/1", "page-a/Staves/2", "page-b/Staves/1", "page-b/Staves/2"):
        (pages / sample).mkdir(parents=True)
    shutil.copy(GOLD / "page-a/Staves/1/transcription.musicxml", pages / "page-a/Staves/1")
    (pages / "page-a/Staves/2/transcription.musicxml").write_text("not xml at all")
    (pages / "page-b/Staves/1/transcription.musicxml").write_text(STAFF_MODEL_OUTPUT)
    shutil.copy(GOLD / "page-a/Staves/2/transcription.musicxml", pages / "page-b/Staves/2")

    folder.write_execution(SampleId("page-a", "1"), Execution(seconds=2.0, error=None))
    folder.write_execution(
        SampleId("page-a", "2"), Execution(seconds=4.0, error="the model said <b>no</b>")
    )
    return folder


def build(folder: PredictionFolder, workspace: Workspace) -> tuple[BuiltReport, str]:
    evaluate(folder, workspace, None, recompute=False, jobs=1)
    report = build_report(folder, workspace)
    return report, report.html.read_text(encoding="utf-8")


class Balance(HTMLParser):
    """Checks that every element is closed, in order."""

    VOID = {"meta", "img", "br", "hr", "col"}
    SVG_LEAVES = {"rect", "line"}

    def __init__(self) -> None:
        super().__init__()
        self.open: list[str] = []
        self.ids: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.ids.extend(value for name, value in attrs if name == "id" and value)
        if tag not in self.VOID:
            self.open.append(tag)

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.ids.extend(value for name, value in attrs if name == "id" and value)

    def handle_endtag(self, tag: str) -> None:
        assert self.open and self.open[-1] == tag, f"</{tag}> closes <{self.open[-1:]}>"
        self.open.pop()


def parse(html: str) -> Balance:
    parser = Balance()
    parser.feed(html)
    parser.close()
    assert parser.open == []
    return parser


# === end to end ===


@pytest.mark.usefixtures("without_tools")
def test_a_report(workspace: Workspace, prediction: PredictionFolder) -> None:
    report, html = build(prediction, workspace)

    assert report.html == prediction.path / "reports" / "report.html"
    assert report.pdf is None
    assert any("Chromium is turned off" in note for note in report.notes)
    assert any("MuseScore is turned off" in note for note in report.notes)

    assert html.startswith("<!DOCTYPE html>")
    parsed = parse(html)
    sections = [
        "warnings",
        "metrics",
        "summary",
        "distributions",
        "scores",
        "pages",
        "samples",
        "samples-to-look-at",
        "analyses",
        "failures",
        "time",
    ]
    found = [anchor for anchor in parsed.ids if anchor in sections]
    assert found == sections

    # the conventions: values as percentages, failures, links into pages/
    assert ">FAIL</td>" in html
    assert 'href="../pages/page-a/Staves/1/"' in html
    assert 'id="sample-page-a-2"' in html
    # nothing a model writes can break the page
    assert "the model said &lt;b&gt;no&lt;/b&gt;" in html
    assert "<b>no</b>" not in html
    # page-a names its score, page-b has no metadata.json
    assert "Sonata I [G-Dur op. 40 Nr. 1]<br>Muzio Clementi" in html
    assert "<em>unknown title</em><br><em>unknown author</em>" in html


@pytest.mark.usefixtures("without_tools")
def test_the_cards(workspace: Workspace, prediction: PredictionFolder) -> None:
    _, html = build(prediction, workspace)

    # two samples can be shown: the failed one and the one without gold are left out
    assert html.count('class="card"') == 2
    assert "BEST 1 of 2" in html and "MEDIAN" not in html and "WORST" not in html
    # page-b/1 compared its normalized file, and the card says so
    assert "invisible header rewritten to the gold&#x27;s: clef 1 G2 → F4, key 0 → +2" in html
    assert 'href="../pages/page-b/Staves/1/transcription.musicxml"' in html
    assert "edits: none" in html
    assert "not rendered, MuseScore is not available" in html
    assert "data:image/jpeg;base64," in html


@pytest.mark.usefixtures("without_tools")
def test_the_tables(workspace: Workspace, prediction: PredictionFolder) -> None:
    _, html = build(prediction, workspace)

    assert "edits by kind" in html
    assert "cannot parse" in html
    assert "transcription.musicxml — 1 failed of 4 (25.00 %)" in html
    assert "batch size" not in html  # an external prediction lists its slowest samples
    assert "slowest samples" in html


@pytest.mark.usefixtures("without_tools")
def test_a_page_level_report(workspace: Workspace) -> None:
    folder = PredictionFolder(write_prediction(workspace, manifest_data()))
    for page in ["page-a", "page-b"]:
        (folder.pages_path / page).mkdir(parents=True)
        shutil.copy(GOLD / page / "transcription.musicxml", folder.pages_path / page)

    _, html = build(folder, workspace)

    parsed = parse(html)
    assert "samples" not in parsed.ids
    assert "pages" in parsed.ids
    assert "scores" in parsed.ids


@pytest.mark.usefixtures("without_tools")
def test_a_single_score_has_no_section(workspace: Workspace) -> None:
    folder = PredictionFolder(
        write_prediction(workspace, manifest_data(split__splits_file="splits.mini.json"))
    )
    (folder.pages_path / "page-a").mkdir(parents=True)
    shutil.copy(GOLD / "page-a" / "transcription.musicxml", folder.pages_path / "page-a")

    _, html = build(folder, workspace)

    assert "scores" not in parse(html).ids


def test_a_report_before_any_evaluation(workspace: Workspace, prediction: PredictionFolder) -> None:
    report = build_report(prediction, workspace)

    html = report.html.read_text()
    parse(html)
    assert "No metric has been computed yet." in html


# === parts ===


def test_html_is_escaped() -> None:
    assert el("td", "a < b", class_="number") == '<td class="number">a &lt; b</td>'
    assert el("a", "x", href='"quoted"', hidden=True, title=None) == (
        '<a href="&quot;quoted&quot;" hidden>x</a>'
    )
    assert el("div", raw("<svg/>"), ["a", 1]) == "<div><svg/>a1</div>"


def test_long_tables_leave_rows_out() -> None:
    shown = limit_rows(list(range(700)), "pages")

    rows = [row for row, _ in shown if row is not None]
    gaps = [gap for row, gap in shown if row is None]
    assert len(rows) == 300
    assert rows[:2] == [0, 1] and rows[-1] == 699 and 350 in rows
    assert gaps == ["… 200 pages left out …", "… 200 pages left out …"]
    assert limit_rows([1, 2], "pages") == [(1, None), (2, None)]


def test_charts_bucket_to_the_maximum() -> None:
    bars = [Bar(value / 1000, value == 999) for value in range(1000)]

    bucketed = bucket(bars)

    assert len(bucketed) == MAX_BARS
    assert bucketed[0] == Bar(0.004, False)
    assert bucketed[-1] == Bar(0.999, True)
    assert [nice_ceiling(value) for value in (0.0, 7.3, 21, 100)] == [1.0, 10.0, 25.0, 100.0]


def test_short_page_names() -> None:
    assert short_page("page-a") == "page-a"
    name = "1d507bc2-87e0-4b61-8bea-6126616c4851_319410a3-e83e-42c4-9c73-1f616d09edf6"
    assert short_page(name) == "1d507bc2-87e…1f616d09edf6"


def test_settings_come_from_the_environment_then_dot_env(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    workspace = Workspace(tmp_path)
    (tmp_path / ".env").write_text("# a comment\nMUSESCORE='/opt/MuseScore 4.AppImage'\nOTHER=x\n")
    monkeypatch.delenv("MUSESCORE", raising=False)
    monkeypatch.delenv("CHROMIUM", raising=False)

    assert workspace.setting("MUSESCORE") == "/opt/MuseScore 4.AppImage"
    assert workspace.setting("CHROMIUM") is None
    monkeypatch.setenv("MUSESCORE", "/usr/bin/mscore")
    assert workspace.setting("MUSESCORE") == "/usr/bin/mscore"


def test_finding_musescore(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    workspace = Workspace(tmp_path)
    program = tmp_path / "bin" / "mscore"
    program.parent.mkdir()
    program.write_text("#!/bin/sh\n")
    program.chmod(0o755)

    monkeypatch.setenv("MUSESCORE", "none")
    assert find_musescore(workspace).problem == "MuseScore is turned off (MUSESCORE=none)."
    monkeypatch.setenv("MUSESCORE", str(tmp_path / "missing.AppImage"))
    assert "was not found at" in str(find_musescore(workspace).problem)
    monkeypatch.delenv("MUSESCORE")
    monkeypatch.setenv("PATH", str(program.parent))
    assert find_musescore(workspace).path == program
    monkeypatch.setenv("PATH", str(tmp_path))
    assert "not on the PATH" in str(find_musescore(workspace).problem)


MUSESCORE = find_musescore(Workspace(REPOSITORY))


@pytest.mark.skipif(MUSESCORE.path is None, reason="MuseScore is not installed")
def test_rendering_with_musescore() -> None:
    assert MUSESCORE.path is not None
    staff = (GOLD / "page-a/Staves/1/transcription.musicxml").read_text()
    two_parts = staff.replace("</score-partwise>", '<part id="P2"></part></score-partwise>')

    # a fresh document, so that the cache does not answer
    marker = f"<!-- {uuid.uuid4()} -->"
    [rendered, refused] = render_scores(MUSESCORE.path, [staff + marker, two_parts])

    assert rendered.png is not None and rendered.png.startswith(b"\x89PNG")
    assert refused.png is None and "2 parts" in str(refused.problem)


def test_value_spec_formats() -> None:
    from musibench.report.common import format_value

    fraction = ValueSpec("NED", "NED", "fraction", "lower")
    assert format_value(fraction, 0.14213) == "14.21"
    assert format_value(fraction, None) == "—"
    assert format_value(ValueSpec("t", "t", "seconds", "lower"), 7.24) == "7.2 s"
