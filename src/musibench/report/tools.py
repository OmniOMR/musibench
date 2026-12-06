"""Finding MuseScore and Chromium (docs/setting-up-musibench-on-your-machine.md).

Each is looked up in its variable (`MUSESCORE`, `CHROMIUM`, from the
environment or `.env`), and otherwise on the `PATH` by its usual names. The
value `none` turns it off.
"""

import shutil
from dataclasses import dataclass
from pathlib import Path

from ..workspace import Workspace

MUSESCORE_NAMES = ("mscore", "musescore", "musescore4", "mscore4portable")
CHROMIUM_NAMES = ("chromium", "chromium-browser", "google-chrome", "google-chrome-stable")


@dataclass(frozen=True)
class Tool:
    """A program found, or why it was not."""

    path: Path | None
    problem: str | None
    """`None` when found; otherwise a sentence for the warnings."""


def find_musescore(workspace: Workspace) -> Tool:
    return find(workspace, "MUSESCORE", MUSESCORE_NAMES, "MuseScore")


def find_chromium(workspace: Workspace) -> Tool:
    return find(workspace, "CHROMIUM", CHROMIUM_NAMES, "Chromium")


def find(workspace: Workspace, variable: str, names: tuple[str, ...], program: str) -> Tool:
    value = workspace.setting(variable)
    if value is not None and value.strip():
        value = value.strip()
        if value.lower() == "none":
            return Tool(None, f"{program} is turned off ({variable}=none).")
        path = Path(value).expanduser()
        if not path.is_absolute():
            found = shutil.which(value)
            path = Path(found) if found else workspace.root / path
        if not path.is_file():
            return Tool(None, f"{program} was not found at {value}, as {variable} says.")
        return Tool(path, None)

    for name in names:
        found = shutil.which(name)
        if found:
            return Tool(Path(found), None)
    return Tool(
        None,
        f"{program} was not found: it is not on the PATH as {' or '.join(names)}, "
        f"and {variable} is not set.",
    )
