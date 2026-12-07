"""Computes the expected values of the OMR-NED reference test with `musicdiff` itself.

Writes `expected.json`. Per pair, it records what `musicdiff`'s own per-file
function returns, the one `diff_ml_training` calls for each pair of files
(`None` for a pair `musicdiff` skips). For the split, it records the overall
score of `diff_ml_training` itself, over the pairs whose files have the same
name, which is all that it compares. Run from the repository root after
`make_omr_ned_scores.py`:

    .venv/bin/python tests/reference/omr-ned/compute_omr_ned_reference.py
"""

import json
import shutil
import tempfile
from importlib.metadata import version
from pathlib import Path

import converter21
import musicdiff
from musicdiff import DetailLevel

HERE = Path(__file__).parent


def main() -> None:
    # as diff_ml_training does first: MEI and Humdrum are read by converter21
    converter21.register()
    pairs: dict[str, dict[str, object] | None] = {}
    same_named: list[str] = []
    with tempfile.TemporaryDirectory() as temporary:
        batch_predicted = Path(temporary) / "predicted"
        batch_gold = Path(temporary) / "gold"
        for folder in (batch_predicted, batch_gold, Path(temporary) / "output"):
            folder.mkdir()

        for pair in sorted((HERE / "gold").iterdir()):
            [gold] = pair.iterdir()
            [predicted] = (HERE / "predicted" / pair.name).iterdir()
            metrics = musicdiff._diff_omr_ned_metrics(predicted, gold, DetailLevel.Default)
            pairs[pair.name] = (
                None
                if metrics is None
                else {
                    "edit_distance": metrics.omr_edit_distance,
                    "gold_size": metrics.gt_numsyms,
                    "predicted_size": metrics.pred_numsyms,
                    "omr_ned": metrics.omr_ned,
                }
            )
            if gold.name == predicted.name:
                same_named.append(pair.name)
                file_name = pair.name + gold.suffix
                shutil.copyfile(predicted, batch_predicted / file_name)
                shutil.copyfile(gold, batch_gold / file_name)

        overall, _ = musicdiff.diff_ml_training(
            str(batch_predicted), str(batch_gold), str(Path(temporary) / "output")
        )

    expected = {
        "musicdiff": version("musicdiff"),
        "pairs": pairs,
        "diff_ml_training": {"pairs": same_named, "omr_ned": overall},
    }
    (HERE / "expected.json").write_text(json.dumps(expected, indent=4) + "\n", encoding="utf-8")
    print(json.dumps(expected, indent=4))


if __name__ == "__main__":
    main()
