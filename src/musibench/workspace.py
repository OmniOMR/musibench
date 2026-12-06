"""The workspace: the folder `musibench` is run from.

Everything Musibench reads and writes, apart from its own package data, is
found relative to the workspace (see docs/prediction-folder-structure.md#the-workspace
and docs/setting-up-musibench-on-your-machine.md):

    datasets/               gold Musicorpus datasets, set up by the user
    adapters/               scripts wrapping local models
    predictions/            one folder per prediction
    metric-environments/    separate environments of some metrics
    .env                    the Musibot URL and API token

Any of them may be a symlink, and none has to exist until it is needed.
"""

from dataclasses import dataclass
from pathlib import Path

from musicorpus import Dataset


class DatasetNotFound(Exception):
    """A dataset named by the user or by a manifest is not in `datasets/`."""


@dataclass(frozen=True)
class Workspace:
    """The workspace folder and the paths Musibench uses inside it."""

    root: Path

    @staticmethod
    def current() -> "Workspace":
        """The workspace is the current working directory."""
        return Workspace(Path.cwd())

    @property
    def datasets(self) -> Path:
        return self.root / "datasets"

    @property
    def adapters(self) -> Path:
        return self.root / "adapters"

    @property
    def predictions(self) -> Path:
        return self.root / "predictions"

    @property
    def metric_environments(self) -> Path:
        return self.root / "metric-environments"

    @property
    def env_file(self) -> Path:
        return self.root / ".env"

    def dataset(self, name: str) -> Dataset:
        """Opens the dataset `datasets/{name}`, or raises `DatasetNotFound`."""
        path = self.datasets / name
        if not self.datasets.is_dir():
            raise DatasetNotFound(
                f"There is no datasets folder in {self.root}, so there is no dataset {name}. "
                "Run musibench from the folder that holds datasets/."
            )
        if not Dataset.is_dataset(path):
            available = ", ".join(dataset.name for dataset in Dataset.find_all(self.datasets))
            raise DatasetNotFound(
                f"There is no dataset {name} in {self.datasets}"
                + (f" (there is {available})." if available else ", which holds no dataset.")
            )
        return Dataset.load(path)
