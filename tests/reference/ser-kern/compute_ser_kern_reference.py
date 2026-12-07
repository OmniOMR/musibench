"""Computes the expected values of the SER for kern reference test with SMT's own code.

Writes `expected.json`. Takes the path of a checkout of
https://github.com/antoniorv6/SMT (commit `20d8240`), and needs a Python with
numpy and loguru, which SMT's `utils.py` imports (a throwaway venv will do).
Run from the repository root after `make_ser_kern_scores.py`:

    python tests/reference/ser-kern/compute_ser_kern_reference.py SMT

Each file goes through what SMT does to its gold before scoring: `parse_kern`
(which cleans it with `clean_kern`), the removal of the header, the joining
and decoding of `smt_trainer.py`, then `compute_poliphony_metrics` of
`eval_functions.py` gives SER. SMT removes the header as the first four
pieces, which is the header line of a score of two spines; Musibench removes
the header line (docs/metrics/ser.md#ser-kern). The script checks that the two
agree on every gold file of two spines, and uses the header line, which is also
what a prediction needs: SMT's predictions have no header, while a predicted
file may.
"""

import json
import sys
from pathlib import Path

HERE = Path(__file__).parent


def main(smt: Path) -> None:
    sys.path.insert(0, str(smt))
    from eval_functions import compute_poliphony_metrics
    from utils import parse_kern

    def decode(pieces: list[str]) -> str:
        # as smt_trainer.py decodes its gold
        text = "".join(pieces)
        return text.replace("<t>", "\t").replace("<b>", "\n").replace("<s>", " ")

    def without_header(pieces: list[str]) -> list[str]:
        if pieces and pieces[0].startswith("**"):
            return pieces[pieces.index("<b>") + 1 :] if "<b>" in pieces else []
        return pieces

    def scored(text: str, gold: bool) -> str:
        pieces = parse_kern(text, krn_format="bekern")
        if gold and pieces[0].startswith("**") and pieces[:4].count("<t>") == 1:
            assert pieces[4:] == without_header(pieces), "SMT's [4:] is the header line"
        return decode(without_header(pieces))

    def ser(golds: list[str], predictions: list[str]) -> float:
        _cer, value, _ler = compute_poliphony_metrics(predictions, golds)
        return float(value)

    pairs: dict[str, object] = {}
    all_gold: list[str] = []
    all_predicted: list[str] = []
    for pair in sorted((HERE / "gold").iterdir()):
        gold = scored((pair / "transcription.krn").read_text(encoding="utf-8"), gold=True)
        try:
            text = (HERE / "predicted" / pair.name / "transcription.krn").read_text("utf-8")
        except UnicodeDecodeError:
            pairs[pair.name] = {"gold_scored": gold, "predicted": "not UTF-8"}
            continue
        predicted = scored(text, gold=False)
        pairs[pair.name] = {
            "gold_scored": gold,
            "predicted_scored": predicted,
            "SER": ser([gold], [predicted]),
        }
        all_gold.append(gold)
        all_predicted.append(predicted)

    expected = {
        "smt": "20d8240",
        "pairs": pairs,
        "split": {"pairs": len(all_gold), "SER": ser(all_gold, all_predicted)},
    }
    (HERE / "expected.json").write_text(
        json.dumps(expected, indent=4, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print(f"Written {len(pairs)} pairs into {HERE / 'expected.json'}")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(Path(sys.argv[1]))
