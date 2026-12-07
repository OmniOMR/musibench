# Changelog for Musibench

Released as `vX.Y.Z` git tags, see [Versioning and releases](docs/versioning-and-releases.md).

Entries are written for whoever installs Musibench, so they describe behaviour and contracts rather than commits. A change of a metric's implementation version is always recorded, because it decides which earlier results new ones can be compared with.


## Unreleased

Nothing released yet. The package, its dependencies and the `musibench` command are set up; see the [README](README.md#todo) for the plan.

- `musibench check PREDICTION` checks a prediction folder against its `prediction.json` and the gold dataset: it reports every problem of the manifest with the field it concerns, refuses a dataset of another major version, and counts the complete samples and the missing outputs. Folders in `pages/` that are not samples of the prediction, undeclared files next to the outputs and unreadable `execution.json` files are warnings.
- `musibench predict` runs a local model over a split with the `cli` runner (see [Performing prediction with local models](docs/performing-prediction-with-local-models.md)), and `musibench predict --resume` continues an interrupted prediction.
- `musibench evaluate` computes the metrics of a prediction into its `metrics/` folder and prints a summary (see [Evaluating a prediction](docs/evaluating-a-prediction.md)). It is incremental: it computes only bindings that are new or whose metric version changed, and samples whose gold or predicted file changed, and an interrupted evaluation continues where it stopped. Samples are evaluated in parallel (`--jobs`).
- Metrics: [OMR-NED](docs/metrics/omr-ned.md) (`omr-ned` 1.0.0, with `musicdiff` 6.0), the [CollabScore edit rates](docs/metrics/collabscore.md) (`collabscore-edit-rate` 1.0.0, with `musicdiff` 6.0), [Symbol Error Rate](docs/metrics/ser.md) for LMX (`ser-lmx` 1.0.0, with `linearized-musicxml` 2.0.0-alpha1, the gold linearized as Zeus prepares its data) and for \*\*kern (`ser-kern` 1.0.0, with SMT's tokenization), [TEDn](docs/metrics/tedn.md) (`tedn` 1.0.0, OLiMPiC's code with `zss` 1.2.0, for gold parts of at most 2500 elements), and the pseudo-metrics *failures* (1.0.0) and *time* (1.0.0).
- `musibench predict --pipeline NAME@VERSION` runs a Musibot pipeline or model over a split (see [Performing prediction with Musibot](docs/performing-prediction-with-musibot.md)), reading the level, inputs and outputs from its signature as [Musibot signatures](docs/musibot-signatures.md) specifies, and `--resume` continues it on the same deployment. `musibench musibot-pipelines` lists what the deployment offers and why a pipeline cannot be used.
- `musibench metrics` lists the metrics that can be chosen with `--metric`.
- `musibench evaluate` builds the [report](docs/report-structure.md) as its last step: `reports/report.html`, self-contained, and `reports/report.pdf` printed by headless Chromium. The cards of the samples to look at show the gold and predicted scores rendered with MuseScore 4, with the edits OMR-NED found in red. MuseScore and Chromium are found on the `PATH` or set with `MUSESCORE` and `CHROMIUM` (see [Setting up Musibench](docs/setting-up-musibench-on-your-machine.md#rendering-scores-and-printing-the-pdf)); without them the report is built with less in it.
- [Invisible header normalization](docs/invisible-header-normalization.md) (1.0.0): before a MusicXML prediction is compared with MusicXML gold, a clef, key or time signature that is invisible at the start of a part in both is rewritten to the gold's, keeping the notes on their staff lines. Recorded by the *header-normalization* pseudo-metric, whose folder keeps the normalized files. It matters for manuscripts (OmniOMR, Dolores) and never applies to printed music.
