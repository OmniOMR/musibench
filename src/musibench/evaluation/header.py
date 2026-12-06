"""The invisible header normalization of predicted MusicXML, and its pseudo-metric.

Specified in docs/invisible-header-normalization.md. The header of a part is
the clef of each staff, the key signature and the time signature at the start
of its first measure. Where the gold's element and the prediction's are both
invisible and their values differ, the prediction's is rewritten to the
gold's by the functions of the LMX library (`lmx.musicxml.omitted_staff_header`),
which keep the notes on their staff lines. The gold is only read.

`normalize_sample` runs in the workers of the evaluation pool. It writes the
normalized file, or removes a stale one, and returns what the line of
`samples.jsonl` needs. lmx is imported inside the functions, like the
libraries of the metrics.
"""

import copy
import xml.etree.ElementTree as ET
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any, ClassVar, Literal

from ..metrics.base import State, SumMetric, ValueSpec
from .store import Status, write_atomically

if TYPE_CHECKING:
    from lmx.musicxml.pitch.Clef import Clef

MUSICXML = "transcription.musicxml"
"""The only file the normalization applies to, on both sides."""

NAME = "header-normalization"
VERSION = "1.0.0"
"""Recorded as `header_normalization_version` by the bindings it feeds."""

PAGES_FOLDER = "pages"
"""The folder of the normalized files, inside the binding folder."""


class HeaderNormalization(SumMetric):
    """The declarations of the pseudo-metric; the evaluation computes its states."""

    NAME: ClassVar[str] = NAME
    VERSION: ClassVar[str] = VERSION
    KIND: ClassVar[Literal["comparison", "introspection"]] = "comparison"
    GOLD_FILES: ClassVar[tuple[str, ...]] = (MUSICXML,)
    PREDICTED_FILES: ClassVar[tuple[str, ...]] = (MUSICXML,)
    VALUES: ClassVar[tuple[ValueSpec, ...]] = (
        ValueSpec("normalized", "normalized", "count", "lower"),
        ValueSpec("clef", "clef", "count", "lower"),
        ValueSpec("key", "key", "count", "lower"),
        ValueSpec("time", "time", "count", "lower"),
        ValueSpec("refused", "refused", "count", "lower"),
    )
    DESCRIPTION: ClassVar[str] = (
        "Predicted MusicXML files whose invisible header was rewritten to the gold's "
        "before comparing."
    )
    SIZE_DESCRIPTION: ClassVar[str] = "one per sample"
    DEPENDENCIES: ClassVar[tuple[str, ...]] = ("linearized-musicxml",)

    @staticmethod
    def state(changes: dict[str, Any] | None, refused: bool) -> State:
        changed = changes or {}
        return {
            "clef": int("clef" in changed),
            "key": int("key" in changed),
            "time": int("time" in changed),
            "normalized": int(bool(changed)),
            "refused": int(refused),
            "samples": 1,
        }

    def finalize(self, state: State) -> dict[str, float | None]:
        return {
            name: float(state[name]) for name in ("normalized", "clef", "key", "time", "refused")
        }

    def size(self, state: State) -> float:
        return float(state["samples"])


# === one sample ===


@dataclass(frozen=True)
class HeaderOutcome:
    """What normalizing one sample gave, for its line of `samples.jsonl`."""

    status: Status
    reason: str | None
    error: str | None
    state: State | None
    changes: dict[str, Any] | None


class Refusal(Exception):
    """The sample cannot be normalized; the prediction is compared as it is."""


def normalize_sample(gold: Path, predicted: Path | None, output: Path) -> HeaderOutcome:
    """Normalizes one predicted file against its gold, writing the result to `output`.

    `output` is written only when something changed, and removed otherwise,
    so that a comparison reads it exactly when it exists.
    """
    from lmx.musicxml.io.read_musicxml_tree_from_file import read_musicxml_tree_from_file
    from lmx.musicxml.io.serialize_musicxml_tree_to_string import (
        serialize_musicxml_tree_to_string,
    )

    output.unlink(missing_ok=True)
    try:
        gold_tree = read_musicxml_tree_from_file(gold)
    except Exception as error:
        return HeaderOutcome("skipped", "gold not usable", describe(error), None, None)
    if predicted is None:
        return HeaderOutcome(
            "failed", "missing file", None, HeaderNormalization.state(None, False), None
        )
    try:
        predicted_tree = read_musicxml_tree_from_file(predicted)
    except Exception as error:
        state = HeaderNormalization.state(None, False)
        return HeaderOutcome("failed", "cannot parse", describe(error), state, None)

    try:
        changes = normalize(gold_tree.getroot(), predicted_tree.getroot())
    except Refusal as refusal:
        return HeaderOutcome("ok", None, str(refusal), HeaderNormalization.state(None, True), None)

    if changes:
        write_atomically(output, serialize_musicxml_tree_to_string(predicted_tree))
    state = HeaderNormalization.state(changes, False)
    return HeaderOutcome("ok", None, None, state, changes or None)


def describe(error: Exception) -> str:
    return str(error) or type(error).__name__


# === the rule ===


def normalize(gold: ET.Element, predicted: ET.Element) -> dict[str, Any]:
    """Rewrites the invisible headers of the predicted `<score-partwise>` in place.

    Returns the changes as `samples.jsonl` records them: `{"clef": {"1":
    "G2 → F4"}, "key": "0 → +2"}` for one part, keyed by part (and staff, as
    `part/staff`) for several. Raises `Refusal`, leaving `predicted` unchanged.
    """
    gold_parts = gold.findall("part")
    predicted_parts = predicted.findall("part")
    if len(gold_parts) != len(predicted_parts):
        raise Refusal(
            f"the gold has {len(gold_parts)} parts and the prediction {len(predicted_parts)}"
        )

    several = len(gold_parts) > 1
    normalized: list[ET.Element] = []
    changes: dict[str, dict[str, str]] = {}
    for number, (gold_part, predicted_part) in enumerate(
        zip(gold_parts, predicted_parts, strict=True), start=1
    ):
        part, part_changes = normalize_part(gold_part, predicted_part, number if several else None)
        normalized.append(part)
        for kind, described in part_changes.items():
            changes.setdefault(kind, {}).update(described)

    # replace the parts only when all of them could be normalized
    for old, new in zip(predicted_parts, normalized, strict=True):
        if old is not new:
            index = list(predicted).index(old)
            predicted.remove(old)
            predicted.insert(index, new)

    # one part: the key and time changes are a plain string, keyed by nothing
    result: dict[str, Any] = {}
    for kind, described in changes.items():
        result[kind] = described[""] if list(described) == [""] else described
    return result


def normalize_part(
    gold: ET.Element, predicted: ET.Element, number: int | None
) -> tuple[ET.Element, dict[str, dict[str, str]]]:
    """The normalized copy of one predicted part (or the part itself), and its changes."""
    from lmx.musicxml.omitted_staff_header.normalize_invisible_header_clef import (
        normalize_invisible_header_clef,
    )
    from lmx.musicxml.omitted_staff_header.normalize_invisible_key_signature import (
        normalize_invisible_key_signature,
    )
    from lmx.musicxml.omitted_staff_header.normalize_invisible_time_signature import (
        normalize_invisible_time_signature,
    )

    label = "" if number is None else str(number)
    gold_header = read_header(gold, "gold")
    predicted_header = read_header(predicted, "prediction")
    if gold_header.staves != predicted_header.staves:
        raise Refusal(
            f"the gold has {gold_header.staves} staves in part {number or 1} "
            f"and the prediction {predicted_header.staves}"
        )
    changes: dict[str, dict[str, str]] = {}
    part = predicted

    try:
        # clefs, staff by staff
        desired: dict[int, Clef] = {}
        for staff in range(1, gold_header.staves + 1):
            gold_clef = gold_header.clefs[staff]
            predicted_clef = predicted_header.clefs[staff]
            if (
                gold_clef.invisible
                and predicted_clef.invisible
                and gold_clef.clef is not None
                and predicted_clef.clef is not None
                and gold_clef.clef != predicted_clef.clef
            ):
                desired[staff] = gold_clef.clef
                key = str(staff) if number is None else f"{number}/{staff}"
                changes.setdefault("clef", {})[key] = (
                    f"{clef_name(predicted_clef.clef)} → {clef_name(gold_clef.clef)}"
                )
        if desired:
            part = copy.deepcopy(part)
            insert_missing_clefs(part, predicted_header.staves)
            targets = [
                desired.get(staff)
                or predicted_header.clefs[staff].clef
                or default_clef(staff, predicted_header.staves)
                for staff in range(1, predicted_header.staves + 1)
            ]
            part = normalize_invisible_header_clef(
                part, targets, when_clef_visible="dont-normalize"
            )

        # the key signature
        gold_key, predicted_key = gold_header.key, predicted_header.key
        if (
            gold_key is not None
            and predicted_key is not None
            and gold_key.invisible
            and predicted_key.invisible
            and gold_key.fifths != predicted_key.fifths
        ):
            part = copy.deepcopy(part) if part is predicted else part
            insert_missing_key(part)
            part = normalize_invisible_key_signature(
                part, gold_key.fifths, when_key_visible="dont-normalize"
            )
            changes["key"] = {
                label: f"{fifths_name(predicted_key.fifths)} → {fifths_name(gold_key.fifths)}"
            }

        # the time signature
        gold_time, predicted_time = gold_header.time, predicted_header.time
        if (
            gold_time is not None
            and predicted_time is not None
            and gold_time.invisible
            and predicted_time.invisible
            and gold_time.signature != predicted_time.signature
        ):
            part = copy.deepcopy(part) if part is predicted else part
            head_attributes(part, create=True)
            part = normalize_invisible_time_signature(
                part, gold_time.element, when_time_visible="dont-normalize"
            )
            changes["time"] = {label: f"{time_name(predicted_time)} → {time_name(gold_time)}"}
    except Refusal:
        raise
    except Exception as error:
        # the LMX functions refuse invisible changes after the header and some notation
        raise Refusal(describe(error)) from error

    return part, changes


# === reading a header ===


@dataclass(frozen=True)
class ClefHeader:
    clef: "Clef | None"
    """`None` for a clef the LMX functions do not know (percussion, TAB)."""

    invisible: bool


@dataclass(frozen=True)
class KeyHeader:
    fifths: int
    invisible: bool


@dataclass(frozen=True)
class TimeHeader:
    element: ET.Element | None = field(compare=False)
    """`None` for no time signature."""

    signature: tuple[tuple[str, str], ...] | None
    invisible: bool


@dataclass(frozen=True)
class Header:
    staves: int
    clefs: dict[int, ClefHeader]
    key: KeyHeader | None
    """`None` when it cannot be normalized: per-staff keys that differ, a non-traditional key."""

    time: TimeHeader | None
    """`None` when it cannot be normalized: per-staff times that differ."""


def read_header(part: ET.Element, side: str) -> Header:
    """The clefs, key and time signature at the start of a part, as the rule reads them."""
    measure = part.find("measure")
    if measure is None:
        raise Refusal(f"a part of the {side} has no measures")
    attributes = head_attributes(part)
    staves = int(attributes.findtext("staves", "1")) if attributes is not None else 1
    elements = list(attributes) if attributes is not None else []

    clefs = {
        staff: read_clef(
            next(
                (
                    element
                    for element in elements
                    if element.tag == "clef" and int(element.get("number", "1")) == staff
                ),
                None,
            ),
            default_clef(staff, staves),
        )
        for staff in range(1, staves + 1)
    }
    keys = [read_key(element) for element in elements if element.tag == "key"]
    times = [read_time(element) for element in elements if element.tag == "time"]
    absent_time = TimeHeader(None, None, invisible=True)
    return Header(
        staves=staves,
        clefs=clefs,
        key=KeyHeader(0, invisible=True) if not keys else agreed(keys),
        time=absent_time if not times else agreed(times),
    )


def agreed[T](headers: Sequence[T | None]) -> T | None:
    """The one value of per-staff elements, if they all agree."""
    first = headers[0]
    return first if all(header == first for header in headers) else None


def read_clef(element: ET.Element | None, default: "Clef") -> ClefHeader:
    """A missing clef is the invisible `default` clef of its staff."""
    from lmx.musicxml.pitch.Clef import Clef

    if element is None:
        return ClefHeader(default, invisible=True)
    invisible = element.get("print-object") == "no"
    if element.findtext("sign") not in ("G", "F", "C"):
        return ClefHeader(None, invisible)
    try:
        return ClefHeader(Clef.from_clef_element(element), invisible)
    except (AssertionError, ValueError):
        return ClefHeader(None, invisible)


def read_key(element: ET.Element) -> KeyHeader | None:
    """A key of 0 counts as invisible: it draws nothing either way."""
    text = element.findtext("fifths")
    if text is None:
        return None
    try:
        fifths = int(text)
    except ValueError:
        return None
    return KeyHeader(fifths, invisible=element.get("print-object") == "no" or fifths == 0)


def read_time(element: ET.Element) -> TimeHeader:
    signature = tuple((child.tag, (child.text or "").strip()) for child in element)
    return TimeHeader(element, signature, invisible=element.get("print-object") == "no")


def head_attributes(part: ET.Element, create: bool = False) -> ET.Element | None:
    from lmx.musicxml.attributes.get_head_attributes import get_head_attributes

    measure = part.find("measure")
    assert measure is not None
    attributes: ET.Element | None = get_head_attributes(measure, create_if_missing=create)
    return attributes


def insert_missing_clefs(part: ET.Element, staves: int) -> None:
    """Makes the invisible clef of every missing clef explicit (see `default_clef`)."""
    from lmx.musicxml.attributes.sort_attributes import sort_attributes

    attributes = head_attributes(part, create=True)
    assert attributes is not None
    present = {int(clef.get("number", "1")) for clef in attributes.findall("clef")}
    for staff in range(1, staves + 1):
        if staff not in present:
            clef = ET.SubElement(attributes, "clef", {"print-object": "no"})
            if staves > 1:
                clef.set("number", str(staff))
            default = default_clef(staff, staves)
            ET.SubElement(clef, "sign").text = default.sign
            ET.SubElement(clef, "line").text = str(default.line)
    sort_attributes(attributes)


def insert_missing_key(part: ET.Element) -> None:
    """Makes a missing key signature an explicit key of 0, which the LMX function rewrites."""
    from lmx.musicxml.attributes.sort_attributes import sort_attributes

    attributes = head_attributes(part, create=True)
    assert attributes is not None
    if attributes.find("key") is None:
        key = ET.SubElement(attributes, "key", {"print-object": "no"})
        ET.SubElement(key, "fifths").text = "0"
        sort_attributes(attributes)


def default_clef(staff: int, staves: int) -> "Clef":
    """The clef a missing clef stands for: G2, and F4 for the lower staff of a grandstaff.

    As the LMX library fills in missing clefs. A staff on its own, even one cut
    out of a grandstaff, gets G2.
    """
    from lmx.musicxml.pitch.Clef import F_CLEF, G_CLEF

    clef: Clef = F_CLEF if staves > 1 and staff == 2 else G_CLEF
    return clef


# === describing ===


def clef_name(clef: "Clef") -> str:
    """`G2`, `F4`, `G2 (octave -1)`."""
    name = f"{clef.sign}{clef.line}"
    if clef.octave_change:
        name += f" (octave {clef.octave_change:+d})"
    return name


def fifths_name(fifths: int) -> str:
    """`0`, `+2`, `-3`."""
    return f"{fifths:+d}" if fifths else "0"


def time_name(time: TimeHeader) -> str:
    """`3/4`, `common`, or `none`."""
    if time.element is None:
        return "none"
    symbol = time.element.get("symbol")
    beats = time.element.findtext("beats")
    beat_type = time.element.findtext("beat-type")
    if beats and beat_type:
        return f"{beats}/{beat_type}" + (f" ({symbol})" if symbol else "")
    if time.element.find("senza-misura") is not None:
        return "senza misura"
    return symbol or "unknown"
