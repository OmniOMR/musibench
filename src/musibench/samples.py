"""Samples: which units of gold data a prediction consists of.

A sample is one page of a dataset viewed at one subdivision level (see *Sample*
in docs/domain-model.md). Which samples take part in a prediction is decided
from the gold data alone, by `select_samples`, and every stage calls it, so
that a sample left out of `pages/` is a failure rather than a sample that does
not exist.
"""

import json
import re
from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path, PurePosixPath
from typing import Any, Literal

from musicorpus import Dataset


class SubdivisionLevel(StrEnum):
    """The levels at which a dataset can be looked at, named as in Musicorpus 1.0.

    The values are the folder names of the subdivisions (`SUBDIVISION_KINDS` of
    the `musicorpus` package), and `Page` for the page itself.
    """

    PAGE = "Page"
    STAVES = "Staves"
    GRANDSTAVES = "Grandstaves"
    SYSTEMS = "Systems"


@dataclass(frozen=True, order=True)
class SampleId:
    """A sample of a prediction. Its level is the prediction's.

    Ordering is by page name and then by subdivision name, both as strings,
    which is the order of `samples.jsonl` (and the order in which the
    `musicorpus` package lists subdivisions: `10` before `2`).
    """

    page: str
    subdivision: str | None
    """The subdivision folder name, `None` at the `Page` level."""

    def relative_path(self, level: SubdivisionLevel) -> PurePosixPath:
        """`{page}` or `{page}/{level}/{subdivision}`.

        The same relative path locates the sample in the gold dataset, in
        `pages/` and in `metrics/*/diagnostics/`.
        """
        if level is SubdivisionLevel.PAGE:
            if self.subdivision is not None:
                raise ValueError(f"A Page-level sample has no subdivision, but {self} has one.")
            return PurePosixPath(self.page)
        if self.subdivision is None:
            raise ValueError(f"A {level}-level sample needs a subdivision, but {self} has none.")
        return PurePosixPath(self.page, level.value, self.subdivision)

    def __str__(self) -> str:
        return self.page if self.subdivision is None else f"{self.page}/{self.subdivision}"


@dataclass(frozen=True)
class GoldSample:
    """A selected sample, with the folder holding its gold data."""

    id: SampleId
    folder: Path
    """The gold sample folder, `musicorpus.Sample.path`."""


MetadataField = str | None | Literal[False]
"""A field of `metadata.json`: a value, `None` if unknown, `False` if not applicable."""

METADATA_FILE = "metadata.json"


@dataclass(frozen=True)
class Score:
    """The score a page belongs to: the pair of fields of its `metadata.json` that name the work.

    Musicorpus has no scores, so pages are grouped by these two fields (see
    *SampleGroup* in docs/domain-model.md). A page without `metadata.json`, or
    without the fields, has `None` for them.
    """

    title_description: MetadataField = None
    author: MetadataField = None

    def to_json(self) -> dict[str, MetadataField]:
        return {"title_description": self.title_description, "author": self.author}

    @staticmethod
    def from_json(data: dict[str, Any]) -> "Score":
        return Score(
            metadata_field(data.get("title_description")), metadata_field(data.get("author"))
        )


def read_score(page_folder: Path) -> Score:
    """The score of a gold page, from its `metadata.json`.

    A file that is missing, is not JSON or is not an object counts as no
    metadata: the page then falls into the score of unknown title and author.
    """
    try:
        data = json.loads((page_folder / METADATA_FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return Score()
    if not isinstance(data, dict):
        return Score()
    return Score.from_json(data)


def metadata_field(value: object) -> MetadataField:
    """`None`, `False` and strings as they are, anything else as a string."""
    if value is None or value is False or isinstance(value, str):
        return value
    return str(value)


@dataclass(frozen=True)
class SampleSelection:
    """The samples of a prediction, and what was left out of them and why."""

    level: SubdivisionLevel
    samples: list[GoldSample]
    """Sorted by `SampleId`."""

    pages: list[str]
    """The pages of the split that are on disk, sorted, including those with no samples."""

    missing_pages: list[str]
    """Pages the split names that are not on disk, sorted."""

    without_inputs: list[SampleId]
    """Samples at the level that lack one of the input files, sorted."""

    scores: dict[str, Score] = field(default_factory=dict)
    """The score of each page in `pages`, from its `metadata.json`."""


class SelectionError(Exception):
    """The split cannot be read: no such splits file, or no such split in it."""


SPLITS_FILE = re.compile(r"^splits(\.(?P<variant>[A-Za-z0-9_\-.]+))?\.json$")
"""`splits.json` or `splits.{variant}.json`, as Musicorpus names them."""


def splits_variant(splits_file: str) -> str | None:
    """The variant of a splits file name, as the `musicorpus` package takes it.

    `splits.json` is `None`, `splits.mini.json` is `mini`. Raises `ValueError`
    for a name that is not a splits file.
    """
    match = SPLITS_FILE.match(splits_file)
    if match is None:
        raise ValueError(
            f"{splits_file!r} is not a splits file name: use splits.json or splits.{{variant}}.json"
        )
    return match.group("variant")


def select_samples(
    dataset: Dataset,
    splits_file: str,
    split: str,
    level: SubdivisionLevel,
    input_files: list[str],
) -> SampleSelection:
    """The samples of a prediction: the one place where they are decided.

    These are all samples at `level`, within the pages of `split` that are on
    disk, whose gold folder holds every one of `input_files`. Raises
    `SelectionError` when the split cannot be read.
    """
    try:
        variant = splits_variant(splits_file)
    except ValueError as error:
        raise SelectionError(str(error)) from error

    splits_path = dataset.splits_path(variant)
    if not splits_path.is_file():
        raise SelectionError(f"The dataset {dataset.name} has no splits file {splits_file}.")
    splits = dataset.splits(variant)
    if split not in splits:
        available = ", ".join(splits.split_names())
        raise SelectionError(
            f"The splits file {splits_file} of {dataset.name} has no split {split!r} "
            f"(it has {available})."
        )

    pages: list[str] = []
    scores: dict[str, Score] = {}
    missing_pages: list[str] = []
    samples: list[GoldSample] = []
    without_inputs: list[SampleId] = []

    for page_name in sorted(set(splits[split])):
        page = dataset.page(page_name)
        if not page.exists():
            missing_pages.append(page_name)
            continue
        pages.append(page_name)
        scores[page_name] = read_score(page.path)

        if level is SubdivisionLevel.PAGE:
            candidates = [(SampleId(page_name, None), page.path)]
        else:
            candidates = [
                (SampleId(page_name, subdivision.name), subdivision.path)
                for subdivision in page.subdivisions(level.value)
            ]

        for sample_id, folder in candidates:
            if all((folder / name).is_file() for name in input_files):
                samples.append(GoldSample(sample_id, folder))
            else:
                without_inputs.append(sample_id)

    samples.sort(key=lambda sample: sample.id)
    without_inputs.sort()
    return SampleSelection(
        level=level,
        samples=samples,
        pages=pages,
        missing_pages=missing_pages,
        without_inputs=without_inputs,
        scores=scores,
    )
