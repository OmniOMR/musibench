"""Symbol Error Rate for LMX and for **kern (docs/metrics/ser.md).

Both are the Levenshtein distance between the gold and the predicted token
sequence, divided by the number of gold tokens, summed before dividing. They
differ in how a file becomes tokens:

- `ser-lmx` linearizes the gold MusicXML as Zeus prepares its data
  (`convert_musicxml.py`), with the invisible header normalized to the LMX
  placeholder, and splits the predicted LMX on whitespace, as OLiMPiC and Zeus
  do. `SER-nt` leaves out the tuplet tokens.
- `ser-kern` cleans and tokenizes both files with SMT's own code, vendored in
  `vendor/smt/`.

The reference tests in `tests/reference/ser-lmx/` and `tests/reference/ser-kern/`
check the tokens and the values against the reference code.
"""

import io
import re
from collections import Counter
from collections.abc import Callable
from pathlib import Path
from typing import Any, ClassVar, Literal

from .base import (
    Alignment,
    Diagnostics,
    GoldUnusable,
    PredictionUnreadable,
    SampleView,
    State,
    SumMetric,
    Table,
    ValueSpec,
    ratio,
)

TUPLET_TOKENS = frozenset({"tuplet:start", "tuplet:stop"})
TUPLET_RATIO = re.compile(r"^\d+in\d+$")
"""Tuplet ratios such as `3in2`, matched by shape as OLiMPiC and Zeus match them."""

MOST_EDITED = 30
"""How many tokens the report's table lists."""


class SerMetric(SumMetric):
    """What `ser-lmx` and `ser-kern` share: tokens in, edits and gold tokens out."""

    KIND: ClassVar[Literal["comparison", "introspection"]] = "introspection"
    SIZE_DESCRIPTION: ClassVar[str] = "number of gold tokens"

    def gold_tokens(self, gold: Path) -> list[str]:
        raise NotImplementedError

    def predicted_tokens(self, pred: Path) -> list[str]:
        raise NotImplementedError

    def tokens(self, gold: Path, pred: Path | None) -> tuple[list[str], list[str]]:
        """Both sequences; a missing prediction is an empty one."""
        gold_tokens = self.gold_tokens(gold)
        return gold_tokens, ([] if pred is None else self.predicted_tokens(pred))

    def evaluate_sample(self, gold: Path, pred: Path | None) -> tuple[State, Diagnostics | None]:
        gold_tokens, predicted_tokens = self.tokens(gold, pred)
        return self.state(gold_tokens, predicted_tokens), edit_diagnostics(
            gold_tokens, predicted_tokens
        )

    def state(self, gold: list[str], predicted: list[str]) -> State:
        return {"edits": distance(gold, predicted), "gold_tokens": len(gold)}

    def finalize(self, state: State) -> dict[str, float | None]:
        return {"SER": ratio(state["edits"], state["gold_tokens"])}

    def size(self, state: State) -> float:
        return float(state["gold_tokens"])

    # === report support ===

    def render_sample(
        self, gold: Path, pred: Path | None, diagnostics: Diagnostics | None
    ) -> SampleView:
        """The two sequences aligned, with the edits highlighted."""
        gold_tokens, predicted_tokens = self.tokens(gold, pred)
        pairs = align(gold_tokens, predicted_tokens)
        counts = Counter(kind(pair) for pair in pairs)
        predicted = "nothing predicted" if pred is None else f"predicted {pred.name}"
        return SampleView(
            figures=(Alignment(f"gold {gold.name} (above) and {predicted} (below)", pairs),),
            lines=(
                f"edits: {counts['substituted']} substituted, {counts['deleted']} deleted, "
                f"{counts['inserted']} inserted, of {len(gold_tokens)} gold tokens",
            ),
        )

    def analyze(self, diagnostics: list[Diagnostics]) -> list[Table]:
        """The tokens most often involved in edits."""
        totals: dict[str, Counter[str]] = {
            name: Counter() for name in ("gold", "substituted", "deleted", "inserted")
        }
        for sample in diagnostics:
            for name, total in totals.items():
                total.update(sample.get(name, {}))
        edited = Counter[str]()
        for name in ("substituted", "deleted", "inserted"):
            edited.update(totals[name])
        rows = []
        for token, edits in sorted(edited.items(), key=lambda item: (-item[1], item[0]))[
            :MOST_EDITED
        ]:
            in_gold = totals["gold"][token]
            rows.append(
                (
                    token,
                    in_gold,
                    totals["substituted"][token],
                    totals["deleted"][token],
                    totals["inserted"][token],
                    None if in_gold == 0 else 100 * edits / in_gold,
                )
            )
        return [
            Table(
                title="tokens most often involved in edits",
                columns=(
                    "token",
                    "in gold",
                    "substituted",
                    "deleted",
                    "inserted",
                    "edits per 100 in gold",
                ),
                rows=tuple(rows),
                note=(
                    f"The {MOST_EDITED} tokens with the most edits over all evaluated samples. "
                    "A substitution is counted on the gold token. Where several alignments are "
                    "equally cheap, one of them is counted."
                ),
            )
        ]


class SerLmx(SerMetric):
    NAME: ClassVar[str] = "ser-lmx"
    VERSION: ClassVar[str] = "1.0.0"
    GOLD_FILES: ClassVar[tuple[str, ...]] = ("transcription.musicxml",)
    PREDICTED_FILES: ClassVar[tuple[str, ...]] = ("transcription.lmx",)
    VALUES: ClassVar[tuple[ValueSpec, ...]] = (
        ValueSpec("SER", "SER", "fraction", "lower"),
        ValueSpec("SER-nt", "SER-nt", "fraction", "lower"),
    )
    DESCRIPTION: ClassVar[str] = (
        "Edit distance between the predicted LMX tokens and the gold linearized as Zeus does it, "
        "divided by the number of gold tokens; SER-nt without tuplet tokens."
    )
    DEPENDENCIES: ClassVar[tuple[str, ...]] = ("linearized-musicxml", "levenshtein")

    def gold_tokens(self, gold: Path) -> list[str]:
        return linearize_gold(gold)

    def predicted_tokens(self, pred: Path) -> list[str]:
        return read_text(pred, PredictionUnreadable, "").rstrip("\r\n").split()

    def state(self, gold: list[str], predicted: list[str]) -> State:
        kept_gold = without_tuplets(gold)
        kept_predicted = without_tuplets(predicted)
        return {
            **super().state(gold, predicted),
            "no_tuplets": {
                "edits": distance(kept_gold, kept_predicted),
                "gold_tokens": len(kept_gold),
            },
        }

    def finalize(self, state: State) -> dict[str, float | None]:
        no_tuplets = state["no_tuplets"]
        return {
            **super().finalize(state),
            "SER-nt": ratio(no_tuplets["edits"], no_tuplets["gold_tokens"]),
        }


class SerKern(SerMetric):
    NAME: ClassVar[str] = "ser-kern"
    VERSION: ClassVar[str] = "1.0.0"
    GOLD_FILES: ClassVar[tuple[str, ...]] = ("transcription.krn",)
    PREDICTED_FILES: ClassVar[tuple[str, ...]] = ("transcription.krn",)
    VALUES: ClassVar[tuple[ValueSpec, ...]] = (ValueSpec("SER", "SER", "fraction", "lower"),)
    DESCRIPTION: ClassVar[str] = (
        "Edit distance between the predicted and the gold **kern tokens, cleaned and tokenized "
        "as the Sheet Music Transformer scores them, divided by the number of gold tokens."
    )
    DEPENDENCIES: ClassVar[tuple[str, ...]] = ("levenshtein",)

    def gold_tokens(self, gold: Path) -> list[str]:
        return kern_tokens(read_text(gold, GoldUnusable, "the gold file is not UTF-8: "))

    def predicted_tokens(self, pred: Path) -> list[str]:
        return kern_tokens(read_text(pred, PredictionUnreadable, ""))


# === tokens ===


def linearize_gold(path: Path) -> list[str]:
    """The gold MusicXML as LMX tokens, as Zeus's `convert_musicxml` makes them.

    Raises `GoldUnusable` where that conversion fails, as Zeus leaves such a
    sample out of its dataset.
    """
    from lmx.musicxml.io.read_musicxml_tree_from_file import read_musicxml_tree_from_file
    from lmx.musicxml.omitted_staff_header.normalize_invisible_header_clef import (
        normalize_invisible_header_clef,
    )
    from lmx.musicxml.omitted_staff_header.normalize_invisible_key_signature import (
        normalize_invisible_key_signature,
    )
    from lmx.musicxml.omitted_staff_header.normalize_invisible_time_signature import (
        normalize_invisible_time_signature,
    )
    from lmx.musicxml.pitch.Clef import F_CLEF, G_CLEF
    from lmx.tokenization.Encoder import Encoder

    try:
        tree = read_musicxml_tree_from_file(path)
    except Exception as error:
        raise GoldUnusable(f"the gold file cannot be parsed: {describe(error)}") from error
    parts = tree.findall("part")
    if len(parts) != 1:
        raise GoldUnusable(f"the gold has {len(parts)} parts, and LMX encodes one")
    part = parts[0]
    is_grandstaff = part.findtext("measure/attributes/staves", "1") == "2"
    try:
        part = normalize_invisible_header_clef(
            part_element=part,
            desired_clef=[G_CLEF, F_CLEF] if is_grandstaff else G_CLEF,
            when_clef_visible="dont-normalize",
        )
        part = normalize_invisible_key_signature(
            part_element=part, desired_key=0, when_key_visible="dont-normalize"
        )
        part = normalize_invisible_time_signature(
            part_element=part, desired_time=None, when_time_visible="dont-normalize"
        )
        encoder = Encoder(errout=io.StringIO())
        encoder.process_part(part)
    except Exception as error:
        raise GoldUnusable(
            f"the gold cannot be converted to LMX as Zeus converts it: {describe(error)}"
        ) from error
    tokens: list[str] = encoder.output_tokens
    # Zeus joins the tokens with spaces and the metric splits them on whitespace again
    return " ".join(tokens).split()


def kern_tokens(text: str) -> list[str]:
    """**kern text as SMT scores it: cleaned, split, decoded and tokenized (docs/metrics/ser.md)."""
    from .vendor.smt.kern import parse_kern, parse_krn_content

    pieces = parse_kern(text, krn_format="kern")
    if pieces and pieces[0].startswith("**"):
        # the spine header line, which SMT removes as the first four pieces
        pieces = pieces[pieces.index("<b>") + 1 :] if "<b>" in pieces else []
    decoded = "".join(pieces).replace("<t>", "\t").replace("<b>", "\n").replace("<s>", " ")
    tokens: list[str] = parse_krn_content(decoded)
    return tokens


def without_tuplets(tokens: list[str]) -> list[str]:
    return [
        token for token in tokens if token not in TUPLET_TOKENS and not TUPLET_RATIO.match(token)
    ]


def read_text(path: Path, error: Callable[[str], Exception], prefix: str) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except (UnicodeDecodeError, OSError) as problem:
        raise error(prefix + describe(problem)) from problem


def describe(error: Exception) -> str:
    message = str(error).strip() or "(no message)"
    return f"{type(error).__name__}: {message}"


# === edits ===


def distance(gold: list[str], predicted: list[str]) -> int:
    """The Levenshtein distance of the token sequences, with the `Levenshtein` package."""
    import Levenshtein

    result: int = Levenshtein.distance(gold, predicted)
    return result


def align(gold: list[str], predicted: list[str]) -> tuple[tuple[str | None, str | None], ...]:
    """One cheapest alignment, as `(gold, predicted)` pairs."""
    import Levenshtein

    pairs: list[tuple[str | None, str | None]] = []
    for tag, g1, g2, p1, p2 in Levenshtein.opcodes(gold, predicted):
        if tag in ("equal", "replace"):
            pairs.extend(zip(gold[g1:g2], predicted[p1:p2], strict=True))
        elif tag == "delete":
            pairs.extend((token, None) for token in gold[g1:g2])
        else:
            pairs.extend((None, token) for token in predicted[p1:p2])
    return tuple(pairs)


def kind(pair: tuple[str | None, str | None]) -> str:
    gold, predicted = pair
    if predicted is None:
        return "deleted"
    if gold is None:
        return "inserted"
    return "equal" if gold == predicted else "substituted"


def edit_diagnostics(gold: list[str], predicted: list[str]) -> dict[str, Any]:
    """The tokens of the gold, and those substituted, deleted and inserted."""
    edits: dict[str, Counter[str]] = {
        name: Counter() for name in ("substituted", "deleted", "inserted")
    }
    for pair in align(gold, predicted):
        what = kind(pair)
        if what != "equal":
            token = pair[1] if what == "inserted" else pair[0]
            assert token is not None
            edits[what][token] += 1
    return {"gold": dict(Counter(gold)), **{name: dict(c) for name, c in edits.items()}}
