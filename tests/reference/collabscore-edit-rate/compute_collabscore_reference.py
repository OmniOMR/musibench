"""Computes the expected values of the CollabScore reference test with CollabScore's own code.

Writes `expected.json`. Takes the path of a checkout of the CollabScore
repository (https://github.com/collabscore/dataset, commit `f6f2330`), whose
`diff_classes.py` counts the operations and the gold objects. Each pair goes
through what `compare_single_score` of its `csd_utils.py` does, at the detail
level of the published results (`-d notesandrests signatures lyrics`). Run
from the repository root after `make_collabscore_scores.py`:

    .venv/bin/python tests/reference/collabscore-edit-rate/compute_collabscore_reference.py PATH

Two things differ from `compare_single_score`, both written down in
docs/metrics/collabscore.md:

- `musicdiff` 6.0 returns `DiffOperation` objects, not the tuples
  `csd_utils.py` indexes, so an operation is given to `MdiffOp` by its fields.
- A predicted file that cannot be parsed is skipped by CollabScore. For such a
  pair, only the gold objects are counted, and the test checks that Musibench
  counts each of them as deleted.
"""

import json
import sys
from importlib.metadata import version
from pathlib import Path

import converter21
import music21 as m21
from musicdiff.annotation import AnnScore
from musicdiff.comparison import Comparison
from musicdiff.m21utils import DetailLevel

HERE = Path(__file__).parent
DETAIL = DetailLevel.NotesAndRests | DetailLevel.Signatures | DetailLevel.Lyrics
CATEGORIES = {"notes": "items", "context": "context", "lyrics": "lyrics"}


def main(collabscore: Path) -> None:
    sys.path.insert(0, str(collabscore))
    from diff_classes import MdiffOp, MdiffScoreReport, ScoreStats

    converter21.register()
    pairs: dict[str, object] = {}
    for pair in sorted((HERE / "gold").iterdir()):
        [gold] = pair.iterdir()
        [predicted] = (HERE / "predicted" / pair.name).iterdir()

        # as compare_single_score
        ground_score = m21.converter.parse(gold, forceSource=True)
        assert isinstance(ground_score, m21.stream.Score)
        annotated_ground = AnnScore(ground_score, DETAIL)
        try:
            predicted_score = m21.converter.parse(predicted, forceSource=True)
        except Exception as error:
            stats = ScoreStats(annotated_ground)
            pairs[pair.name] = {
                "predicted": f"cannot be parsed: {type(error).__name__}",
                "gold": {
                    "notes": stats.nb_notes,
                    "context": stats.nb_context,
                    "lyrics": stats.nb_lyrics,
                },
            }
            continue
        assert isinstance(predicted_score, m21.stream.Score)
        annotated_predicted = AnnScore(predicted_score, DETAIL)
        diff_list, _cost = Comparison.annotated_scores_diff(annotated_predicted, annotated_ground)

        report = MdiffScoreReport(pair.name, "", "")
        report.pred_stats = ScoreStats(annotated_predicted)
        report.ground_stats = ScoreStats(annotated_ground)
        for diff in diff_list:
            # the types and ids are only for CollabScore's HTML pages, and finding them
            # reads AnnNote.general_note, which musicdiff 6.0 no longer has
            op = MdiffOp(diff.name, diff.obj1, diff.obj2, diff.edit_distance, "", "", "", "")
            report.add(op)

        gold_counts = {
            "notes": report.ground_stats.nb_notes,
            "context": report.ground_stats.nb_context,
            "lyrics": report.ground_stats.nb_lyrics,
        }
        result: dict[str, object] = {}
        for category, scope in CATEGORIES.items():
            sub = report.sublist(op_categ=scope)
            try:
                _formula, rate = sub.metric()
            except ZeroDivisionError:
                rate = "division by zero"
            result[category] = {
                "operations": sub.nb_diffs,
                "gold": gold_counts[category],
                "by_name": {name: ops.nb_diffs() for name, ops in sorted(sub.aggr_ops.items())},
                "rate": rate,
            }
        result["all_operations"] = report.nb_diffs
        pairs[pair.name] = result

    expected = {"musicdiff": version("musicdiff"), "collabscore": "f6f2330", "pairs": pairs}
    (HERE / "expected.json").write_text(json.dumps(expected, indent=4) + "\n", encoding="utf-8")
    print(f"Written {len(pairs)} pairs into {HERE / 'expected.json'}")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(Path(sys.argv[1]))
