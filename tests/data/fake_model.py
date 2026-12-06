"""A made-up model for testing the `cli` runner.

Usage: fake_model.py [options] SAMPLE_DIR [SAMPLE_DIR ...]

For each sample folder, it writes the requested output files. Each holds the
sorted names of what was in the folder before the model wrote anything, so a
test can see what the model was given.
"""

import argparse
import json
import sys
import time
from pathlib import Path


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", action="append", default=[], help="File to write")
    parser.add_argument(
        "--skip",
        action="append",
        default=[],
        help="Write nothing for samples whose path contains this",
    )
    parser.add_argument("--extra", help="Also write this undeclared file")
    parser.add_argument(
        "--intermediate", action="store_true", help="Also write a Staves/1/ subfolder"
    )
    parser.add_argument("--stderr", help="Print this to the error output")
    parser.add_argument("--sleep", type=float, default=0.0)
    parser.add_argument("--exit", type=int, default=0)
    parser.add_argument(
        "--calls", type=Path, help="Append the sample folders of this call to this file"
    )
    parser.add_argument("samples", nargs="+", type=Path)
    args = parser.parse_args()

    if args.calls is not None:
        with args.calls.open("a") as calls:
            calls.write(json.dumps([str(sample) for sample in args.samples]) + "\n")

    time.sleep(args.sleep)

    for sample in args.samples:
        if any(skip in str(sample) for skip in args.skip):
            continue
        given = json.dumps(sorted(path.name for path in sample.iterdir()))
        for name in args.output:
            (sample / name).write_text(given)
        if args.extra:
            (sample / args.extra).write_text("extra")
        if args.intermediate:
            (sample / "Staves" / "1").mkdir(parents=True)
            (sample / "Staves" / "1" / "transcription.musicxml").write_text("intermediate")

    if args.stderr:
        print(args.stderr, file=sys.stderr)
    sys.exit(args.exit)


if __name__ == "__main__":
    main()
