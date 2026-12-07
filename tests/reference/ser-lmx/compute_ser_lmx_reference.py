"""Computes the expected values of the SER for LMX reference test with Zeus's and OLiMPiC's code.

Writes `expected.json`. Takes the paths of checkouts of
https://github.com/OmniOMR/zeus (commit `02f2579`) and
https://github.com/ufal/olimpic-icdar24 (commit `f4f45ac`). Each gold file
becomes LMX through Zeus's `convert_musicxml`, the function that makes Zeus's
datasets from MusiCorpus, which skips a sample it cannot convert. SER and
SER-nt come from Zeus's `symbol_error_rate`, checked against OLiMPiC's
`ser_metric`, per pair and over all pairs together. Run from the repository
root after `make_ser_lmx_scores.py`:

    .venv/bin/python tests/reference/ser-lmx/compute_ser_lmx_reference.py ZEUS OLIMPIC
"""

import importlib.util
import json
import sys
import tempfile
from importlib.metadata import version
from pathlib import Path
from types import ModuleType

HERE = Path(__file__).parent


def module_from(path: Path, name: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def main(zeus: Path, olimpic: Path) -> None:
    sys.path.insert(0, str(zeus / "src"))
    from zeus.evaluation.symbol_error_rate import is_tuplet_token, symbol_error_rate
    from zeus.musicorpus.convert_musicxml import convert_musicxml
    from zeus.musicorpus.musicorpus_sample import MusicorpusSample

    ser_metric = module_from(olimpic / "zeus" / "ser_metric.py", "olimpic_ser_metric").ser_metric

    def no_tuplets(token: str) -> bool:
        return not is_tuplet_token(token)

    def values(gold: list[str], predicted: list[str]) -> dict[str, float]:
        result = {
            "SER": symbol_error_rate(gold, predicted),
            "SER-nt": symbol_error_rate(gold, predicted, keep=no_tuplets),
        }
        olimpic_result = ser_metric(gold, predicted)
        assert result == {"SER": olimpic_result["SER"], "SER-nt": olimpic_result["SERnotuplets"]}
        return result

    pairs: dict[str, object] = {}
    all_gold: list[str] = []
    all_predicted: list[str] = []
    with tempfile.TemporaryDirectory() as temporary:
        for pair in sorted((HERE / "gold").iterdir()):
            sample = MusicorpusSample(
                musicorpus_path=pair, subdivision="Staves", page_name=pair.name
            )
            output = Path(temporary) / pair.name
            try:
                convert_musicxml(output_path=output, mc_sample=sample)
            except Exception as error:
                pairs[pair.name] = {"gold": f"not converted: {type(error).__name__}: {error}"}
                continue
            converted = output / sample.get_zeus_sample_name()
            gold = converted.with_suffix(".lmx").read_text(encoding="utf-8")

            try:
                predicted = (HERE / "predicted" / pair.name / "transcription.lmx").read_text(
                    encoding="utf-8"
                )
            except UnicodeDecodeError:
                pairs[pair.name] = {"gold_lmx": gold, "predicted": "not UTF-8"}
                continue
            pairs[pair.name] = {"gold_lmx": gold, **values([gold], [predicted])}
            all_gold.append(gold)
            all_predicted.append(predicted)

    expected = {
        "linearized-musicxml": version("linearized-musicxml"),
        "zeus": "02f2579",
        "olimpic": "f4f45ac",
        "pairs": pairs,
        "split": {"pairs": len(all_gold), **values(all_gold, all_predicted)},
    }
    (HERE / "expected.json").write_text(json.dumps(expected, indent=4) + "\n", encoding="utf-8")
    print(f"Written {len(pairs)} pairs into {HERE / 'expected.json'}")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    main(Path(sys.argv[1]), Path(sys.argv[2]))
