# Musibench

Benchmarking rig for testing OMR models against [Musicorpus](https://github.com/OmniOMR/musicorpus)-compatible datasets. Comes with a built-in connector for models deployed to [Musibot](https://github.com/OmniOMR/musibot).


## Documentation

User documentation:

- [Setting up Musibench on your machine](docs/setting-up-musibench-on-your-machine.md)
- [Performing prediction with local models](docs/performing-prediction-with-local-models.md)
- [Performing prediction with Musibot](docs/performing-prediction-with-musibot.md)
- [Evaluating a prediction](docs/evaluating-a-prediction.md)
- Comparing predictions

Design:

- [Who are the users](docs/who-are-the-users.md)
- [Domain model](docs/domain-model.md)

Interfaces:

- [Prediction folder structure](docs/prediction-folder-structure.md)
- [Metrics API](docs/metrics-api.md)

Technical documentation:

- [Report structure](docs/report-structure.md)
- [Rough edges](docs/rough-edges.md)


## TODO

### 1. Finalize the documentation and specify all formats

- [ ] Write the **Comparing predictions** user guide: `musibench compare`, the compatibility check (dataset name and major version, split, level, metric bindings and versions), the table of split-level values, per-sample differences, introspection metrics left out by default. Then link it from the README and from [Evaluating a prediction](docs/evaluating-a-prediction.md).
- [ ] Specify the `comparisons/` folder structure (one folder per *Comparison*, its naming, what it contains).
- [ ] Specify the `metrics/` folder format in [Prediction folder structure](docs/prediction-folder-structure.md#metrics): per-binding subfolder, binding and metric version file, per-sample file (sample ID, state, values, diagnostics), aggregates file (per page, whole split).
- [ ] Decide how evaluation detects that a prediction changed since it was evaluated (e.g. a fingerprint of `pages/`), as promised in [Evaluating again](docs/evaluating-a-prediction.md#evaluating-again).
- [x] Specify the `reports/` folder beyond `report.html` (assets, PDF export), see [Report structure](docs/report-structure.md#file-format).
- [ ] PDF reports for well-known models, attached to a release page of this repository. They are the `report.pdf` of the model's evaluation (see [Report structure](docs/report-structure.md#file-format)); decide which models and datasets get one.
- [x] Verify the OMR-NED and TEDn normalizers against the `musicdiff`/collabscore and olimpic implementations, so that micro-averaging is defined correctly ([Metrics API](docs/metrics-api.md#the-accumulator-interface)).
- [ ] Decide how the OMR-NED notes/context/lyrics values are defined ([Metrics API](docs/metrics-api.md#the-notescontextlyrics-values)): CollabScore's edit rates differ from OMR-NED.
- [ ] Check that [`musicdiff`](https://github.com/gregchapman-dev/musicdiff) can be embedded for OMR-NED (dependencies, python version, speed), and how the notes/context/lyrics sub-variants map onto one computation with several values.
- [ ] Write down the complete `prediction.json` schema (all fields per runner) in one place, possibly as a JSON schema.
- [ ] Specify the Musibot signature rules in a technical document: how the level, input and outputs are read from a signature, and which signatures are refused (now only described in the [user guide](docs/performing-prediction-with-musibot.md#which-pipelines-can-be-used)).

### 2. Set up the python toolchain and versioning

- [ ] Set up the package, tooling, checks and versioning the same way as in [Musicorpus](https://github.com/OmniOMR/musicorpus) and [Zeus](https://github.com/OmniOMR/zeus) (see their `docs/versioning-and-releases.md`).
- [ ] Settle the minimal python version based on the dependencies (`musicorpus`, `musibot-client`, `musicdiff`, ...) and resolve the TODO in [Setting up Musibench](docs/setting-up-musibench-on-your-machine.md) and in [Rough edges](docs/rough-edges.md).

### 3. Architect and implement the codebase

- [ ] Design the codebase architecture (modules for datasets and samples, the prediction runners, metrics, reports, the CLI) and document it in the technical documentation.
- [ ] Implement it according to the documentation. Keep in mind that evaluation must read only files at the prediction's own subdivision level: intermediate outputs at other levels live in the same `pages/` folder.
