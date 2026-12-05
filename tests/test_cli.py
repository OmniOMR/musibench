"""Tests for the command registry and the CLI's conventions.

Building the parser imports every command module, so this whole file runs in
well under a second. That is itself worth protecting: a stray top-level
`import music21` in a command module would put seconds in front of
`musibench --help`.
"""

import re
import subprocess
import sys

import pytest

from musibench.cli.run import COMMANDS, Command, build_parser, package_version

KEBAB_CASE = re.compile(r"^[a-z][a-z0-9]*(-[a-z0-9]+)*$")

HEAVY_MODULES = ["music21", "musicdiff", "converter21", "numpy", "lmx", "zss", "apted", "httpx"]


@pytest.mark.parametrize("command", COMMANDS, ids=lambda command: command.NAME)
def test_every_command_declares_itself(command: Command) -> None:
    assert isinstance(command.NAME, str) and command.NAME
    assert isinstance(command.DESCRIPTION, str) and command.DESCRIPTION
    assert KEBAB_CASE.match(command.NAME)


def test_command_names_are_unique() -> None:
    names = [command.NAME for command in COMMANDS]

    assert len(set(names)) == len(names)


def test_the_parser_builds() -> None:
    assert build_parser().prog == "musibench"


def test_the_package_knows_its_version() -> None:
    assert package_version() != "unknown (not installed)"


def test_version_is_printed() -> None:
    result = subprocess.run(
        [sys.executable, "-m", "musibench", "--version"],
        capture_output=True,
        text=True,
        check=True,
    )

    assert result.stdout.strip() == f"musibench {package_version()}"


def test_building_the_parser_imports_no_heavy_module() -> None:
    code = (
        "import sys\n"
        "from musibench.cli.run import build_parser\n"
        "build_parser()\n"
        f"print(' '.join(m for m in {HEAVY_MODULES!r} if m in sys.modules))\n"
    )
    result = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, check=True
    )

    assert result.stdout.strip() == ""
