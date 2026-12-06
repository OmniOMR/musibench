"""Rendering the scores of the cards to PNG with MuseScore, through lmx.

See docs/architecture.md#report.

All scores of a report are rendered in one call of `lmx.musescore.render_staff`,
which starts MuseScore once for the whole batch. Renderings are cached in a
temporary folder by the hash of the MusicXML, so a report built again renders
only what is new.

lmx renders one staff or one grandstaff, so only scores with one part are
rendered. It means to remove system and page breaks, but looks for them in the
wrong place (`part/measure/print` below the part), so they are removed here.
"""

import hashlib
import tempfile
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path

CACHE = Path(tempfile.gettempdir()) / "musibench-renderings"

DPI = 200
CACHE_VERSION = f"lmx-render-staff dpi={DPI} v1"
"""Part of the cache key: change it when the rendering changes."""


@dataclass(frozen=True)
class Rendering:
    png: bytes | None
    problem: str | None
    """Why there is no image: several parts, too long, MuseScore failed."""


class RenderingFailed(Exception):
    """MuseScore did not run through; the message is for the report's warnings."""


def render_scores(musescore: Path, documents: list[str]) -> list[Rendering]:
    """One rendering per MusicXML document, in their order. Raises `RenderingFailed`."""
    results: dict[int, Rendering] = {}
    batch: list[tuple[int, ET.Element, Path]] = []
    CACHE.mkdir(parents=True, exist_ok=True)

    for index, document in enumerate(documents):
        cached = CACHE / f"{cache_key(document)}.png"
        if cached.is_file():
            results[index] = Rendering(cached.read_bytes(), None)
            continue
        try:
            root = ET.fromstring(document)
        except ET.ParseError as error:
            results[index] = Rendering(None, f"not MusicXML: {error}")
            continue
        parts = root.findall("part")
        if len(parts) != 1:
            results[index] = Rendering(
                None,
                f"the score has {len(parts)} parts, and only one staff or grandstaff is rendered",
            )
            continue
        batch.append((index, without_breaks(parts[0]), cached))

    if batch:
        render_batch(musescore, batch, results)
    return [results[index] for index in range(len(documents))]


def render_batch(
    musescore: Path, batch: list[tuple[int, ET.Element, Path]], results: dict[int, Rendering]
) -> None:
    from lmx.musescore.MuseScore import MuseScore
    from lmx.musescore.render_staff import render_staff

    with tempfile.TemporaryDirectory(prefix="musibench-render-") as temporary:
        outputs = [Path(temporary) / f"{position}.png" for position in range(len(batch))]
        overflown: list[int] = []
        try:
            render_staff(
                MuseScore(musescore, version="unknown"),
                [part for _, part, _ in batch],
                outputs,
                dpi=DPI,
                on_page_overflow="return-index",
                overflown_sample_indices=overflown,
            )
        except Exception as error:
            raise RenderingFailed(
                f"MuseScore ({musescore}) failed to render the scores: {error}"
            ) from error

        for position, (index, _, cached) in enumerate(batch):
            if position in overflown or not outputs[position].is_file():
                results[index] = Rendering(None, "the score is too long to render on one line")
                continue
            png = outputs[position].read_bytes()
            cached.write_bytes(png)
            results[index] = Rendering(png, None)


def without_breaks(part: ET.Element) -> ET.Element:
    for element in part.iter("print"):
        element.attrib.pop("new-system", None)
        element.attrib.pop("new-page", None)
    return part


def cache_key(document: str) -> str:
    return hashlib.sha256(f"{CACHE_VERSION}\n{document}".encode()).hexdigest()
