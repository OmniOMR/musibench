"""Writes the gold and predicted scores of the TEDn reference test.

The gold scores are made up with the helpers of the SER for LMX reference
(`../ser-lmx/make_ser_lmx_scores.py`), so that the test data is ours to
license. Each prediction is written twice: as LMX, which OLiMPiC's
`TEDn_lmx_xml` takes, and as the MusicXML that the `lmx` Decoder makes of it,
which Musibench takes, as Zeus writes its MusicXML output. Run from the
repository root, then `compute_tedn_reference.py` to compute the expected values:

    .venv/bin/python tests/reference/tedn/make_tedn_scores.py
    .venv/bin/python tests/reference/tedn/compute_tedn_reference.py OLIMPIC
"""

import importlib.util
import io
import re
import shutil
from pathlib import Path
from types import ModuleType

from lmx.musicxml.io.serialize_musicxml_tree_to_string import serialize_musicxml_tree_to_string
from lmx.musicxml.part_to_score import part_to_score
from lmx.tokenization.Decoder import Decoder

HERE = Path(__file__).parent


def ser_lmx_helpers() -> ModuleType:
    path = HERE.parent / "ser-lmx" / "make_ser_lmx_scores.py"
    spec = importlib.util.spec_from_file_location("ser_lmx_make_scores", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


helpers = ser_lmx_helpers()
STAFF, GRANDSTAFF, WITH_TRIPLETS = helpers.STAFF, helpers.GRANDSTAFF, helpers.WITH_TRIPLETS
lmx, edited, without_tuplets, musicxml = (
    helpers.lmx,
    helpers.edited,
    helpers.without_tuplets,
    helpers.musicxml,
)


def decoded(tokens: list[str]) -> str:
    """The MusicXML the `lmx` Decoder makes of LMX tokens, as Zeus writes it."""
    decoder = Decoder(errout=io.StringIO())
    decoder.process_text(" ".join(tokens))
    return serialize_musicxml_tree_to_string(part_to_score(decoder.part_element))


def with_dynamics(xml: str) -> str:
    """A forte in the first bar, a <direction> that LMX does not encode."""
    direction = (
        '<direction placement="below"><direction-type><dynamics><f/></dynamics>'
        "</direction-type></direction>"
    )
    return re.sub(r"(</attributes>)", r"\1" + direction, xml, count=1)


WITH_DYNAMICS = with_dynamics(STAFF)

PAIRS: list[tuple[str, str, str, str]] = [
    # name, gold MusicXML, predicted LMX (for OLiMPiC), predicted MusicXML (for Musibench)
    ("identical", STAFF, " ".join(lmx(STAFF)), decoded(lmx(STAFF))),
    ("edits", STAFF, " ".join(edited(lmx(STAFF))), decoded(edited(lmx(STAFF)))),
    ("tuplets", WITH_TRIPLETS, " ".join(without_tuplets(lmx(WITH_TRIPLETS))),
     decoded(without_tuplets(lmx(WITH_TRIPLETS)))),
    ("too-much", STAFF, " ".join(lmx(STAFF) * 2), decoded(lmx(STAFF) * 2)),
    ("grandstaff", GRANDSTAFF, " ".join(lmx(GRANDSTAFF)), decoded(lmx(GRANDSTAFF))),
    ("grandstaff-as-staff", GRANDSTAFF, " ".join(lmx(STAFF)), decoded(lmx(STAFF))),
    # the full flavor counts what LMX cannot say
    ("dynamics", WITH_DYNAMICS, " ".join(lmx(WITH_DYNAMICS)), decoded(lmx(WITH_DYNAMICS))),
    # OLiMPiC asserts one gold part
    ("two-parts", musicxml(helpers.MELODY, parts=2), " ".join(lmx(STAFF)), decoded(lmx(STAFF))),
    # predictions Musibench cannot compare: OLiMPiC's empty part, given as empty LMX
    ("not-xml", STAFF, "", "<score-partwise><part id='P1'><measure>"),
    ("two-predicted-parts", STAFF, "", musicxml(helpers.MELODY, parts=2)),
]  # fmt: skip


def main() -> None:
    for folder in ("gold", "predicted"):
        shutil.rmtree(HERE / folder, ignore_errors=True)
    for name, gold, predicted_lmx, predicted_musicxml in PAIRS:
        gold_folder, predicted_folder = HERE / "gold" / name, HERE / "predicted" / name
        gold_folder.mkdir(parents=True)
        predicted_folder.mkdir(parents=True)
        (gold_folder / "transcription.musicxml").write_text(gold, encoding="utf-8")
        (predicted_folder / "transcription.lmx").write_text(predicted_lmx, encoding="utf-8")
        (predicted_folder / "transcription.musicxml").write_text(
            predicted_musicxml, encoding="utf-8"
        )
    print(f"Written {len(PAIRS)} pairs into {HERE}")


if __name__ == "__main__":
    main()
