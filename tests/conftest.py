"""Fixtures shared by the tests: the fixture dataset, workspaces and manifests.

The fixture dataset is described in `tests/data/generate.py`.
"""

import copy
import json
from pathlib import Path
from typing import Any

import pytest
from musicorpus import Dataset

from musibench.workspace import Workspace

DATA = Path(__file__).parent / "data"

FIXTURE_DATASET = "Musibench.Fixture"

EXTERNAL_MANIFEST: dict[str, Any] = {
    "musibench_version": "0.1.0",
    "model": {"name": "my-model-2026-11-30", "runner": "external"},
    "dataset": {"name": FIXTURE_DATASET, "version": "1.0"},
    "split": {"splits_file": "splits.json", "name": "test"},
    "subdivision_level": "Page",
    "input_files": ["image.jpg"],
    "output_files": ["transcription.musicxml"],
    "created_at": "2026-11-30T08:00:00Z",
}
"""The external manifest of docs/prediction-folder-structure.md, on the fixture dataset."""


@pytest.fixture
def dataset() -> Dataset:
    return Dataset.load(DATA / "datasets" / FIXTURE_DATASET)


@pytest.fixture
def workspace(tmp_path: Path) -> Workspace:
    """An empty workspace whose `datasets/` links to the fixture datasets."""
    root = tmp_path / "workspace"
    root.mkdir()
    (root / "datasets").symlink_to(DATA / "datasets", target_is_directory=True)
    return Workspace(root)


def manifest_data(**changes: Any) -> dict[str, Any]:
    """A copy of `EXTERNAL_MANIFEST` with some fields replaced, or removed by `None`.

    Nested fields are named with `__`, as in `model__runner="cli"`.
    """
    data = copy.deepcopy(EXTERNAL_MANIFEST)
    for dotted, value in changes.items():
        *parents, key = dotted.split("__")
        target = data
        for parent in parents:
            target = target[parent]
        if value is None:
            del target[key]
        else:
            target[key] = value
    return data


def write_prediction(
    workspace: Workspace, manifest: dict[str, Any], name: str = "my-prediction"
) -> Path:
    """A prediction folder in the workspace holding only the manifest."""
    folder = workspace.predictions / name
    folder.mkdir(parents=True)
    (folder / "prediction.json").write_text(json.dumps(manifest, indent=4), encoding="utf-8")
    return folder


def write_outputs(prediction: Path, relative: str, *names: str) -> None:
    """Writes made-up output files into `pages/{relative}`."""
    folder = prediction / "pages" / relative
    folder.mkdir(parents=True, exist_ok=True)
    for name in names:
        (folder / name).write_text("made up\n", encoding="utf-8")
