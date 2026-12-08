# Musibench

Benchmarking rig for testing OMR models against [Musicorpus](https://github.com/OmniOMR/musicorpus)-compatible datasets. It evaluates with the metrics the OMR community actually publishes: [OMR-NED](docs/metrics/omr-ned.md) via `musicdiff`, the [CollabScore edit rates](docs/metrics/collabscore.md) for notes, context and lyrics, [Symbol Error Rate](docs/metrics/ser.md) for LMX and \*\*kern and, on request, [TEDn](docs/metrics/tedn.md). Each one is built on its authors' reference implementation and documented down to which operations it counts and how it is aggregated, so the numbers it reports are the numbers the original code reports. Comes with a built-in connector for models deployed to [Musibot](https://github.com/OmniOMR/musibot).


## Documentation

User documentation:

- [Setting up Musibench on your machine](docs/setting-up-musibench-on-your-machine.md)
- [Performing prediction with local models](docs/performing-prediction-with-local-models.md)
- [Performing prediction with Musibot](docs/performing-prediction-with-musibot.md)
- [Evaluating a prediction](docs/evaluating-a-prediction.md)
- [Invisible header normalization](docs/invisible-header-normalization.md) — how predicted MusicXML is matched to the gold's hidden clefs and key signatures before comparing

Design:

- [Who are the users](docs/who-are-the-users.md)
- [Domain model](docs/domain-model.md)

Interfaces:

- [Prediction folder structure](docs/prediction-folder-structure.md)
- [Metrics API](docs/metrics-api.md)

Metrics:

- [OMR-NED](docs/metrics/omr-ned.md) — normalized edit distance of the whole score, via [`musicdiff`](https://github.com/gregchapman-dev/musicdiff) ([Sheet Music Benchmark](https://arxiv.org/pdf/2506.10488))
- [CollabScore edit rates](docs/metrics/collabscore.md) — share of notes, context objects and lyrics to correct ([CollabScore](https://github.com/collabscore/dataset))
- [Symbol Error Rate](docs/metrics/ser.md) — for LMX ([OLiMPiC](https://github.com/ufal/olimpic-icdar24), [Zeus](https://github.com/OmniOMR/zeus)) and \*\*kern ([Sheet Music Transformer](https://github.com/antoniorv6/SMT))
- [TEDn](docs/metrics/tedn.md) — tree edit distance on MusicXML ([OLiMPiC](https://github.com/ufal/olimpic-icdar24)), computed only on request
- *Shelved:* [MTN metrics](docs/metrics/mtn.md) — symbol, structure and note-level metrics on the Music Tree Notation ([COMREF](https://github.com/CVC-DAG/comref-converter)) — not in v1, see the page for why

Technical documentation:

- [Report structure](docs/report-structure.md)
- [Musibot signatures](docs/musibot-signatures.md)
- [Architecture](docs/architecture.md)
- [Metric environments](docs/metric-environments.md)
- [Versioning and releases](docs/versioning-and-releases.md)
- [Rough edges](docs/rough-edges.md)


## TODO

### 1. Finalize the documentation and specify all formats

- [x] Specify the `metrics/` folder format in [Prediction folder structure](docs/prediction-folder-structure.md#metrics): per-binding subfolder, binding and metric version file, per-sample file (sample ID, state, values, diagnostics), aggregates file (per page, whole split).
- [x] Decide how evaluation detects that a prediction changed since it was evaluated: SHA-256 of the gold and predicted file of every sample, in [`samples.jsonl`](docs/prediction-folder-structure.md#samplesjsonl).
- [x] Specify the `reports/` folder beyond `report.html` (assets, PDF export), see [Report structure](docs/report-structure.md#file-format).
- [ ] PDF reports for well-known models, attached to a release page of this repository. They are the `report.pdf` of the model's evaluation (see [Report structure](docs/report-structure.md#file-format)); decide which models and datasets get one.
- [x] Verify the OMR-NED and TEDn normalizers against the `musicdiff`/collabscore and olimpic implementations, so that micro-averaging is defined correctly ([Metrics API](docs/metrics-api.md#the-accumulator-interface)).
- [x] Document each metric on its own page, with its reference implementation ([OMR-NED](docs/metrics/omr-ned.md), [CollabScore](docs/metrics/collabscore.md), [SER](docs/metrics/ser.md), [TEDn](docs/metrics/tedn.md), [MTN](docs/metrics/mtn.md)).
- [ ] Resolve the open questions on the metric pages: the `musicdiff` detail level of the Sheet Music Benchmark, and SMT's \*\*kern normalization (ask the authors). MTN's open questions wait until it is brought back.
- [ ] Choose the reference implementations of mAP for layout and objects, and document them like the other metrics.
- [x] Check that [`musicdiff`](https://github.com/gregchapman-dev/musicdiff) can be embedded for OMR-NED and the CollabScore edit rates (dependencies, python version, speed), and whether both can share one `musicdiff` run per sample. It can: pure Python from PyPI, Python ≥ 3.12, about 0.25 s per page ([OMR-NED](docs/metrics/omr-ned.md#versions-dependencies-and-speed)). The two metrics cannot share a run: CollabScore uses a narrower detail level ([CollabScore](docs/metrics/collabscore.md#how-it-is-computed)), so they stay independent.
- [x] Decide which `musicdiff` version computes the CollabScore edit rates: 6.0 for both metrics, to keep one Python environment; the small difference from CollabScore's published numbers (made with 5.1) is accepted ([CollabScore](docs/metrics/collabscore.md#musicdiff-version)).
- [x] For each metric, plan a test that reproduces the reference implementation's numbers on a few samples, so the claim that the numbers match is checked: `tests/reference/` for OMR-NED, the CollabScore edit rates, SER for LMX and for kern, and TEDn. mAP gets one with its implementation.
- [x] Specify the Musibot signature rules in a technical document: how the level, input and outputs are read from a signature, and which signatures are refused: [Musibot signatures](docs/musibot-signatures.md).

### 2. Set up the python toolchain and versioning

- [x] Set up the package, tooling, checks and versioning the same way as in [Musicorpus](https://github.com/OmniOMR/musicorpus) and [Zeus](https://github.com/OmniOMR/zeus) (see their `docs/versioning-and-releases.md`): `pyproject.toml` with the version from git tags, ruff, mypy, pytest, a GitHub Actions workflow, a changelog, and [Versioning and releases](docs/versioning-and-releases.md).
- [x] Settle the minimal python version based on the dependencies (`musicorpus`, `musibot-client`, `musicdiff`, ...): Python 3.12, required by `musicdiff` 6.0; the others need 3.10 or 3.11.

### 3. Architect and implement the codebase

- [x] Design the codebase architecture (modules for datasets and samples, the prediction runners, metrics, reports, the CLI) and document it in the technical documentation: [Architecture](docs/architecture.md).
- [ ] Implement it according to the documentation, in the [implementation order](docs/architecture.md#implementation-order). Keep in mind that evaluation must read only files at the prediction's own subdivision level: intermediate outputs at other levels live in the same `pages/` folder.
