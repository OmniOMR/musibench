"""Printing `report.html` to `report.pdf` with headless Chromium.

See docs/report-structure.md#file-format.
"""

import subprocess
from pathlib import Path

TIMEOUT = 300
"""Seconds; a long report of a large split takes a while to lay out."""


class PrintingFailed(Exception):
    """Chromium did not produce the PDF; the message says why."""


def print_pdf(chromium: Path, html: Path, pdf: Path) -> None:
    """Prints the report, replacing `pdf` only when printing succeeds."""
    temporary = pdf.with_name(pdf.name + ".tmp.pdf")
    temporary.unlink(missing_ok=True)
    try:
        result = subprocess.run(
            [
                str(chromium),
                "--headless",
                "--no-pdf-header-footer",
                f"--print-to-pdf={temporary.resolve()}",
                html.resolve().as_uri(),
            ],
            capture_output=True,
            text=True,
            timeout=TIMEOUT,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        raise PrintingFailed(f"{chromium} could not print the report: {error}") from error
    if not temporary.is_file() or temporary.stat().st_size == 0:
        output = (result.stderr or result.stdout).strip().splitlines()[-3:]
        raise PrintingFailed(
            f"{chromium} did not print the report (exit code {result.returncode})"
            + (": " + " ".join(output) if output else "")
        )
    temporary.replace(pdf)
