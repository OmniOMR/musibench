"""Tests for selecting the samples of a prediction from gold."""

from pathlib import Path, PurePosixPath

import pytest
from musicorpus import Dataset

from musibench.samples import (
    SampleId,
    Score,
    SelectionError,
    SubdivisionLevel,
    read_score,
    select_samples,
    splits_variant,
)


def ids(*samples: str) -> list[SampleId]:
    """`page-a` or `page-a/2` as sample ids."""
    result = []
    for sample in samples:
        page, _, subdivision = sample.partition("/")
        result.append(SampleId(page, subdivision or None))
    return result


def test_page_level_selects_pages_of_the_split_with_the_input(dataset: Dataset) -> None:
    selection = select_samples(dataset, "splits.json", "test", SubdivisionLevel.PAGE, ["image.jpg"])

    assert [sample.id for sample in selection.samples] == ids("page-a", "page-b", "page-d")
    assert selection.pages == ["page-a", "page-b", "page-d"]
    assert selection.missing_pages == ["page-gone"]
    assert selection.without_inputs == []
    assert selection.scores == {
        "page-a": Score("Sonata I [G-Dur op. 40 Nr. 1]", "Muzio Clementi"),
        "page-b": Score(None, None),
        "page-d": Score(False, False),
    }


def test_staff_level_selects_the_staves_with_the_input(dataset: Dataset) -> None:
    selection = select_samples(
        dataset, "splits.json", "test", SubdivisionLevel.STAVES, ["image.jpg"]
    )

    # page-b/2 has no gold MusicXML, but it has the input, so it is a sample.
    assert [sample.id for sample in selection.samples] == ids(
        "page-a/1", "page-a/2", "page-b/1", "page-b/2"
    )
    assert selection.without_inputs == ids("page-b/3")
    # page-d has no staves, but it is still a page of the split
    assert selection.pages == ["page-a", "page-b", "page-d"]


def test_samples_need_every_input_file(dataset: Dataset) -> None:
    selection = select_samples(
        dataset,
        "splits.json",
        "test",
        SubdivisionLevel.STAVES,
        ["image.jpg", "transcription.musicxml"],
    )

    assert [sample.id for sample in selection.samples] == ids("page-a/1", "page-a/2", "page-b/1")
    assert selection.without_inputs == ids("page-b/2", "page-b/3")


def test_a_sample_knows_its_gold_folder(dataset: Dataset) -> None:
    selection = select_samples(
        dataset, "splits.json", "test", SubdivisionLevel.GRANDSTAVES, ["image.jpg"]
    )

    [sample] = selection.samples
    assert sample.id == SampleId("page-a", "1")
    assert sample.folder == dataset.path / "page-a" / "Grandstaves" / "1"


def test_a_level_no_page_has_selects_nothing(dataset: Dataset) -> None:
    selection = select_samples(
        dataset, "splits.json", "test", SubdivisionLevel.SYSTEMS, ["image.jpg"]
    )

    assert selection.samples == []
    assert selection.pages == ["page-a", "page-b", "page-d"]


def test_an_alternative_splits_file(dataset: Dataset) -> None:
    selection = select_samples(
        dataset, "splits.mini.json", "test", SubdivisionLevel.PAGE, ["image.jpg"]
    )

    assert [sample.id for sample in selection.samples] == ids("page-a")


def test_a_missing_splits_file_is_an_error(dataset: Dataset) -> None:
    with pytest.raises(SelectionError, match="no splits file splits.other.json"):
        select_samples(dataset, "splits.other.json", "test", SubdivisionLevel.PAGE, [])


def test_a_missing_split_is_an_error(dataset: Dataset) -> None:
    with pytest.raises(SelectionError, match="no split 'dev'.*train, validation, test"):
        select_samples(dataset, "splits.json", "dev", SubdivisionLevel.PAGE, [])


def test_splits_variant() -> None:
    assert splits_variant("splits.json") is None
    assert splits_variant("splits.mini.json") == "mini"
    with pytest.raises(ValueError):
        splits_variant("test.json")
    with pytest.raises(ValueError):
        splits_variant("../splits.json")


def test_sample_ids_sort_by_page_and_then_subdivision_as_strings() -> None:
    assert sorted(ids("b/1", "a/2", "a/10")) == ids("a/10", "a/2", "b/1")


def test_relative_paths() -> None:
    assert SampleId("p", None).relative_path(SubdivisionLevel.PAGE) == PurePosixPath("p")
    assert SampleId("p", "3").relative_path(SubdivisionLevel.STAVES) == PurePosixPath("p/Staves/3")
    with pytest.raises(ValueError):
        SampleId("p", "3").relative_path(SubdivisionLevel.PAGE)
    with pytest.raises(ValueError):
        SampleId("p", None).relative_path(SubdivisionLevel.SYSTEMS)


@pytest.mark.parametrize(
    ("content", "expected"),
    [
        (None, Score(None, None)),
        ("not json", Score(None, None)),
        ("[1, 2]", Score(None, None)),
        ('{"author": "Clementi"}', Score(None, "Clementi")),
        ('{"title_description": false, "author": null}', Score(False, None)),
        ('{"title_description": 40, "author": "Clementi"}', Score("40", "Clementi")),
    ],
)
def test_the_score_of_a_page(tmp_path: Path, content: str | None, expected: Score) -> None:
    if content is not None:
        (tmp_path / "metadata.json").write_text(content, encoding="utf-8")

    assert read_score(tmp_path) == expected
