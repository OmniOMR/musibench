"""Writes the gold and predicted **kern files of the SER for kern reference test.

The files are made up here, so that the test data is ours to license. Each
pair targets one step of SMT's cleaning and tokenization. Run from the
repository root, then `compute_ser_kern_reference.py` to compute the expected
values:

    .venv/bin/python tests/reference/ser-kern/make_ser_kern_scores.py
    python tests/reference/ser-kern/compute_ser_kern_reference.py SMT
"""

import shutil
from pathlib import Path

HERE = Path(__file__).parent

# a piano score: bass spine, treble spine, with a chord, numbered barlines,
# and the interpretations SMT's clean_kern removes
GOLD = """**kern\t**kern
*staff2\t*staff1
*clefF4\t*clefG2
*k[]\t*k[]
*M4/4\t*M4/4
=1\t=1
4C\t4c 4e 4g
4G\t4d
2C\t2e
=2\t=2
*\t*
1CC\t1c
*tuplet\t*
==\t==
*-\t*-
"""

PLAIN = """*clefF4\t*clefG2
*k[]\t*k[]
*M4/4\t*M4/4
=\t=
4C\t4c 4e 4g
4G\t4d
2C\t2e
=\t=
1CC\t1c
==\t==
*-\t*-"""
"""The gold as SMT scores it: no header, no numbers, no removed lines."""

ONE_SPINE = """**kern
*clefG2
*M3/4
=1
4c
4d
4e
==
*-
"""


def bekern(text: str) -> str:
    """Written as SMT's bekern pieces: `·` between the parts of a note, `@` after a duration."""
    return (
        text.replace("4c 4e 4g", "4@·c 4@·e 4@·g")
        .replace("1CC", "1@·C·C")
        .replace("2e", "2@·e·/")
        .replace("**kern", "**bekern")
    )


PAIRS: list[tuple[str, str, str | bytes]] = [
    # name, gold, predicted
    ("identical", GOLD, GOLD),
    ("as-smt-scores-it", GOLD, PLAIN),
    ("bekern", GOLD, bekern(GOLD)),
    ("wrong-pitch", GOLD, GOLD.replace("4G\t4d", "4A\t4d")),
    ("missing-chord-note", GOLD, GOLD.replace("4c 4e 4g", "4c 4g")),
    ("missing-line", GOLD, GOLD.replace("4G\t4d\n", "")),
    ("extra-cell", GOLD, GOLD.replace("4G\t4d", "4G\t4d\t4r")),
    ("stem-pieces", GOLD, GOLD.replace("4d", "4d /").replace("1c", "1c \\")),
    ("empty-prediction", GOLD, ""),
    ("one-spine", ONE_SPINE, ONE_SPINE.replace("4d", "4f")),
    ("not-utf8", GOLD, GOLD.replace("4d", "4d\xff").encode("latin-1")),
]


def main() -> None:
    for folder in ("gold", "predicted"):
        shutil.rmtree(HERE / folder, ignore_errors=True)
    for name, gold, predicted in PAIRS:
        gold_path = HERE / "gold" / name / "transcription.krn"
        predicted_path = HERE / "predicted" / name / "transcription.krn"
        gold_path.parent.mkdir(parents=True)
        predicted_path.parent.mkdir(parents=True)
        gold_path.write_text(gold, encoding="utf-8")
        if isinstance(predicted, bytes):
            predicted_path.write_bytes(predicted)
        else:
            predicted_path.write_text(predicted, encoding="utf-8")
    print(f"Written {len(PAIRS)} pairs into {HERE}")


if __name__ == "__main__":
    main()
