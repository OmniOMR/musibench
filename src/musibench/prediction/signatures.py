"""Reading a Musibot signature as a prediction (docs/musibot-signatures.md).

A signature is two lists of path patterns. This module decides whether a
pipeline with that signature can be evaluated on its own, at which level, which
files of a sample it is sent and which of its outputs are the sample's.
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import PurePosixPath

from ..samples import SampleId, SubdivisionLevel

SLOT = re.compile(r"\{(\*?)([^{}]*)\}")
"""A whole path segment that is a slot: `{}`, `{name}`, `{*}` or `{*name}`."""

SUBDIVISION_LEVELS = {
    level.value: level for level in SubdivisionLevel if level is not SubdivisionLevel.PAGE
}


@dataclass(frozen=True)
class Pattern:
    """A pattern Musibench understands: a file of a page, or of a subdivision."""

    level: SubdivisionLevel
    slot: str | None
    """The slot segment as written, e.g. `{*s}`; `None` at `Page` level."""

    file_name: str
    optional: bool

    @property
    def named(self) -> bool:
        """Whether the slot is bound by a name, rather than anonymous."""
        match = SLOT.fullmatch(self.slot or "")
        return match is not None and match.group(2) != ""


def parse_pattern(pattern: str) -> Pattern | None:
    """The pattern, or `None` if it has any other shape than those two."""
    optional = pattern.endswith("?")
    segments = (pattern[:-1] if optional else pattern).split("/")

    def is_file_name(segment: str) -> bool:
        return segment not in ("", ".", "..") and "{" not in segment and "}" not in segment

    if len(segments) == 1 and is_file_name(segments[0]):
        return Pattern(SubdivisionLevel.PAGE, None, segments[0], optional)
    if (
        len(segments) == 3
        and segments[0] in SUBDIVISION_LEVELS
        and SLOT.fullmatch(segments[1])
        and is_file_name(segments[2])
    ):
        return Pattern(SUBDIVISION_LEVELS[segments[0]], segments[1], segments[2], optional)
    return None


@dataclass(frozen=True)
class UsablePipeline:
    """How a usable pipeline maps onto the samples of a prediction."""

    level: SubdivisionLevel
    input_files: tuple[str, ...]
    """The required inputs, by file name: the prediction's `input_files`."""

    output_files: tuple[str, ...]
    """The required outputs of the sample: the prediction's `output_files` at first."""

    optional_output_files: tuple[str, ...]
    """Declared once a sample has produced them."""

    def sample_prefix(self, sample: SampleId) -> str:
        """Where the sample's files are in its Musibot page: `` or `Staves/3/`."""
        if self.level is SubdivisionLevel.PAGE:
            return ""
        return f"{self.level}/{sample.subdivision}/"

    def is_input(self, path: str) -> bool:
        """Whether a path of a Musibot page is one of the uploaded inputs."""
        parts = PurePosixPath(path).parts
        if self.level is SubdivisionLevel.PAGE:
            return len(parts) == 1 and parts[0] in self.input_files
        return len(parts) == 3 and parts[0] == self.level.value and parts[2] in self.input_files

    def describe_outputs(self) -> str:
        """`transcription.musicxml, transcription.lmx?`"""
        return ", ".join([*self.output_files, *(f"{name}?" for name in self.optional_output_files)])


@dataclass(frozen=True)
class UnusablePipeline:
    reason: str


def read_signature(
    inputs: Sequence[str], outputs: Sequence[str]
) -> UsablePipeline | UnusablePipeline:
    """Applies the rules of docs/musibot-signatures.md in their order."""
    parsed: list[Pattern] = []
    for pattern in inputs:
        understood = parse_pattern(pattern)
        if understood is None:
            return UnusablePipeline(f"reads a path Musibench does not understand: {pattern}")
        parsed.append(understood)
    if not any(not pattern.optional for pattern in parsed):
        return UnusablePipeline("reads no file of a sample")

    levels = {pattern.level for pattern in parsed}
    if len(levels) > 1:
        return UnusablePipeline("reads several subdivision levels at once")
    [level] = levels

    slots = {pattern.slot for pattern in parsed}
    if level is not SubdivisionLevel.PAGE and (
        len(slots) > 1 or not all(pattern.named for pattern in parsed)
    ):
        return UnusablePipeline("its inputs are not tied to one sample")
    [slot] = slots

    sample_outputs = [
        pattern
        for pattern in (parse_pattern(output) for output in outputs)
        if pattern is not None and pattern.level is level and pattern.slot == slot
    ]
    required = tuple(dict.fromkeys(p.file_name for p in sample_outputs if not p.optional))
    optional = tuple(
        dict.fromkeys(
            p.file_name for p in sample_outputs if p.optional and p.file_name not in required
        )
    )
    if not required:
        if optional:
            return UnusablePipeline("may write nothing at the level it reads")
        return UnusablePipeline("writes nothing at the level it reads")

    return UsablePipeline(
        level=level,
        input_files=tuple(dict.fromkeys(p.file_name for p in parsed if not p.optional)),
        output_files=required,
        optional_output_files=optional,
    )
