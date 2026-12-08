"""Tests for `musibench metrics` and the registry it lists."""

import argparse
import subprocess
import sys
import types
from pathlib import Path
from typing import ClassVar, Literal

import pytest

from musibench.cli import metrics_command
from musibench.cli.metrics_command import abbreviate, format_table
from musibench.metrics import registry
from musibench.metrics.base import Diagnostics, State, ValueSpec
from musibench.metrics.registry import RegisteredMetric

HEAVY_MODULES = ["music21", "musicdiff", "converter21", "numpy", "lmx", "zss", "httpx"]


class FakeMetric:
    NAME: ClassVar[str] = "fake-ned"
    VERSION: ClassVar[str] = "1.0.0"
    KIND: ClassVar[Literal["comparison", "introspection"]] = "comparison"
    GOLD_FILES: ClassVar[tuple[str, ...]] = (
        "transcription.musicxml",
        "transcription.mei",
        "transcription.krn",
    )
    PREDICTED_FILES: ClassVar[tuple[str, ...]] = ("transcription.musicxml",)
    VALUES: ClassVar[tuple[ValueSpec, ...]] = (ValueSpec("NED", "NED", "fraction", "lower"),)
    DESCRIPTION: ClassVar[str] = "A fake."
    SIZE_DESCRIPTION: ClassVar[str] = "nothing"
    DEPENDENCIES: ClassVar[tuple[str, ...]] = ()

    def evaluate_sample(self, gold: Path, pred: Path | None) -> tuple[State, Diagnostics | None]:
        return {}, None

    def merge(self, states: list[State]) -> State:
        return {}

    def finalize(self, state: State) -> dict[str, float | None]:
        return {}

    def size(self, state: State) -> float:
        return 0.0


@pytest.fixture
def fake_registry(monkeypatch: pytest.MonkeyPatch) -> None:
    module = types.ModuleType("musibench_fake_metric")
    monkeypatch.setattr(module, "FakeMetric", FakeMetric, raising=False)
    monkeypatch.setitem(sys.modules, "musibench_fake_metric", module)
    monkeypatch.setattr(
        registry,
        "REGISTRY",
        (
            RegisteredMetric("fake-ned", "musibench_fake_metric", "FakeMetric"),
            RegisteredMetric("fake-time", "musibench_fake_metric", "FakeMetric", True),
        ),
    )


def test_listing_skips_the_always_computed_metrics(
    fake_registry: None, capsys: pytest.CaptureFixture[str]
) -> None:
    metrics_command.execute(argparse.ArgumentParser(), argparse.Namespace())

    assert capsys.readouterr().out.splitlines() == [
        "METRIC    KIND        DEFAULT  GOLD FILES                        PREDICTED FILES",
        "fake-ned  comparison  yes      transcription.{musicxml,mei,krn}  transcription.musicxml",
    ]


def test_a_metric_must_be_registered_under_its_own_name(fake_registry: None) -> None:
    entry = RegisteredMetric("other-name", "musibench_fake_metric", "FakeMetric")

    with pytest.raises(RuntimeError, match="calls itself 'fake-ned'"):
        entry.load()


def test_find(fake_registry: None) -> None:
    assert registry.find("fake-ned") == registry.REGISTRY[0]
    assert registry.find("ser") is None


@pytest.mark.parametrize(
    ("names", "expected"),
    [
        (("transcription.musicxml",), "transcription.musicxml"),
        (("transcription.musicxml", "transcription.mei"), "transcription.{musicxml,mei}"),
        (("layout.json", "transcription.krn"), "layout.json, transcription.krn"),
        (("image.distorted.jpg", "image.distorted.png"), "image.distorted.{jpg,png}"),
        (("README",), "README"),
    ],
)
def test_abbreviate(names: tuple[str, ...], expected: str) -> None:
    assert abbreviate(names) == expected


def test_format_table_has_no_trailing_spaces() -> None:
    assert format_table(("A", "B"), [("long", "x"), ("s", "")]) == ["A     B", "long  x", "s"]


def test_listing_the_metrics_imports_no_heavy_module() -> None:
    code = (
        "import argparse, sys\n"
        "from musibench.cli import metrics_command\n"
        "metrics_command.execute(argparse.ArgumentParser(), argparse.Namespace())\n"
        f"print(' '.join(m for m in {HEAVY_MODULES!r} if m in sys.modules), file=sys.stderr)\n"
    )
    result = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, check=True
    )

    assert result.stderr.strip() == ""
