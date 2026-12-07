"""Computes the expected values of the TEDn reference test with OLiMPiC's own code.

Writes `expected.json`. Takes the path of a checkout of
https://github.com/ufal/olimpic-icdar24 (commit `f4f45ac`), and runs its
`TEDn_lmx_xml` in the `full` flavor on each pair, with the predicted LMX, as
OLiMPiC's `zeus/tedn_metric.py` does for a dataset; for the split, it sums
the costs as that script does. A pair whose gold OLiMPiC refuses (it asserts
one part) is recorded as such. Run from the repository root after
`make_tedn_scores.py`:

    .venv/bin/python tests/reference/tedn/compute_tedn_reference.py OLIMPIC
"""

import io
import json
import sys
from importlib.metadata import version
from pathlib import Path

HERE = Path(__file__).parent


def main(olimpic: Path) -> None:
    sys.path.insert(0, str(olimpic))
    from app.evaluation.TEDn_lmx_xml import TEDn_lmx_xml

    pairs: dict[str, object] = {}
    edit_cost, gold_cost, counted = 0, 0, 0
    for pair in sorted((HERE / "gold").iterdir()):
        gold = (pair / "transcription.musicxml").read_text(encoding="utf-8")
        predicted = (HERE / "predicted" / pair.name / "transcription.lmx").read_text("utf-8")
        try:
            result = TEDn_lmx_xml(predicted, gold, flavor="full", errout=io.StringIO())
        except AssertionError:
            pairs[pair.name] = {"gold": "refused: OLiMPiC asserts a single part"}
            continue
        pairs[pair.name] = {"edit_cost": result.edit_cost, "gold_cost": result.gold_cost}
        edit_cost += result.edit_cost
        gold_cost += result.gold_cost
        counted += 1

    expected = {
        "zss": version("zss"),
        "olimpic": "f4f45ac",
        "pairs": pairs,
        "split": {
            "pairs": counted,
            "edit_cost": edit_cost,
            "gold_cost": gold_cost,
            "TEDn": 100 * edit_cost / gold_cost,
        },
    }
    (HERE / "expected.json").write_text(json.dumps(expected, indent=4) + "\n", encoding="utf-8")
    print(f"Written {len(pairs)} pairs into {HERE / 'expected.json'}")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(Path(sys.argv[1]))
