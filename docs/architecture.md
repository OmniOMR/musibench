# Architecture

This page describes how the code of Musibench is organized: its modules, the types they exchange, how each command flows through them, and the order in which they are built. It translates the rest of the documentation into code. The user guides, the [Domain model](domain-model.md), the [Prediction folder structure](prediction-folder-structure.md), the [Metrics API](metrics-api.md) and the [Report structure](report-structure.md) are the specification, and this page refers to them rather than repeating them. When the code and those pages disagree, the pages win, or are changed first.


## Principles

**Files are the interface between the stages.** Musibench works in three stages, and each one reads only what the previous ones wrote to disk:

```
predict    gold dataset + model           →  prediction.json, pages/ (with execution.json)
evaluate   gold dataset + pages/          →  metrics/
report     prediction.json + metrics/     →  reports/  (+ gold and predicted files for the cards)
```

No stage passes objects in memory to the next one. This is what lets a prediction made outside Musibench (`external`) enter at the second stage, lets `evaluate` add a metric to an old prediction, and lets each stage be tested on a folder written by hand. `musibench evaluate` runs the evaluation and then the report in one command, but the report still reads `metrics/` from disk.

**Gold decides which samples there are.** The samples of a prediction are always computed from the gold dataset, the split, the level and the input files (see *Sample* in the [Domain model](domain-model.md)), never from the contents of `pages/`. One function does this, and every stage calls it.

**Metrics are pure; the framework does the I/O.** A metric gets two file paths and returns a state, a JSON-serializable dict. It does not know about prediction folders, hashes, failures being counted, parallelism or where its results are stored. Everything that is the same for all metrics (choosing bindings, deciding what to recompute, handling missing and unparseable files, merging per page, per score and per split, writing `metrics/`) is written once, in the evaluation module.

**Heavy imports are deferred.** music21, musicdiff, lmx, zss and httpx are imported inside the functions that use them, never at module level of the CLI or of the metric registry. `musibench --help` and `musibench metrics` must answer immediately. `tests/test_cli.py` already guards the CLI.

**One process, parallel over samples.** Evaluation is CPU-bound pure Python, so it runs samples in a process pool (`--jobs`). Prediction with Musibot is network-bound and uses the threads of the Musibot client. Prediction with a local model runs one subprocess at a time, because the model itself usually uses the whole GPU or all cores.


## Package layout

```
src/musibench/
  __init__.py
  cli/                       one module per command, plus run.py which registers them
    run.py
    predict_command.py       musibench predict (both runners, and --resume)
    check_command.py         musibench check
    evaluate_command.py      musibench evaluate
    metrics_command.py       musibench metrics
    musibot_pipelines_command.py   musibench musibot-pipelines
  workspace.py               the workspace folder: datasets/, predictions/, adapters/, metric-environments/, .env
  samples.py                 SampleId, SubdivisionLevel, selecting the samples of a split from gold
  prediction/
    manifest.py              prediction.json: PredictionManifest, reading, writing, validation
    folder.py                PredictionFolder: paths in pages/, execution.json, which outputs exist
    check.py                 checking a folder against its manifest and the dataset
    cli_runner.py            running a local command over batches of samples
    musibot_runner.py        running a Musibot pipeline over samples
    signatures.py            reading level, inputs and outputs from a Musibot signature
  metrics/
    base.py                  Metric protocol, ValueSpec, the exceptions a metric may raise
    registry.py              the list of metrics, with lazy imports of the implementations
    omr_ned.py               one module per metric
    collabscore.py
    ser.py                   ser-lmx and ser-kern
    tedn.py
    failures.py              the pseudo-metrics
    time.py
    musicdiff_io.py          parsing scores for musicdiff, shared by omr-ned and collabscore
    environment.py, driver.py   metric environments, once a metric needs one (see below)
    environments/            their recipes (package data)
    vendor/                  reference code copied with attribution (see below)
  evaluation/
    bindings.py              MetricBinding, choosing bindings from --metric and the output files
    header.py                the invisible header normalization of predicted MusicXML (via lmx)
    store.py                 one binding folder of metrics/: binding.json, samples.jsonl, aggregates.json, diagnostics/
    plan.py                  what is up to date and what to compute
    evaluate.py              the steps of musibench evaluate, from the check to metrics/
    run.py                   computing the samples, in a process pool, writing as they finish
    aggregate.py             merging per page, per score and per split, distribution statistics
    console.py               the summary printed by musibench evaluate
  report/
    data.py                  ReportData: everything the report shows, loaded from the prediction folder
    sections/                one module per section of the report
    html.py                  building HTML elements, escaping
    charts.py                the sorted charts, as inline SVG
    build.py                 building reports/ from the prediction folder: the steps below
    rendering.py             rendering scores to PNG with MuseScore (via lmx), with a cache
    pdf.py                   printing report.html with headless Chromium
    tools.py                 finding MuseScore and Chromium (PATH, or MUSESCORE and CHROMIUM)
    assets/                  report.css (package data)
tests/
  data/                      a tiny fixture dataset and prediction folders, generated and committed
  reference/                 samples and the numbers the reference implementations give on them
```

The layout follows the stages. `prediction/` writes prediction folders, `evaluation/` writes `metrics/`, and `report/` writes `reports/`. `samples.py` and `prediction/manifest.py` and `folder.py` are shared by all three. `metrics/` is used by `evaluation/` (values) and by `report/` (renderings and analyses).

**No template engine.** The report is static HTML with tables, images and SVG charts, and no JavaScript. It is built in Python with a small element builder in `report/html.py` (with `html.escape` from the standard library), so there is no new dependency and the structure of each section is ordinary, type-checked Python. The charts are a few rectangles and lines, drawn as SVG by `report/charts.py`. matplotlib is installed anyway (music21 needs it), but its SVG output is large and hard to style like the rest of the report.


## Shared types

These types are passed between the modules. They are sketches: the exact fields follow the specification pages.

```python
class SubdivisionLevel(StrEnum):
    PAGE = "Page"
    STAVES = "Staves"
    GRANDSTAVES = "Grandstaves"
    SYSTEMS = "Systems"


@dataclass(frozen=True, order=True)
class SampleId:
    page: str
    subdivision: str | None  # None at the Page level

    def relative_path(self, level: SubdivisionLevel) -> PurePosixPath: ...


@dataclass(frozen=True)
class GoldSample:
    id: SampleId
    folder: Path  # the gold sample folder, from musicorpus.Sample.path


@dataclass(frozen=True)
class SampleSelection:
    level: SubdivisionLevel
    samples: list[GoldSample]  # sorted by SampleId
    pages: list[str]  # pages of the split on disk, sorted, with or without samples
    missing_pages: list[str]  # named by the split, not on disk
    without_inputs: list[SampleId]  # samples at the level that lack an input file


def select_samples(
    dataset: musicorpus.Dataset,
    splits_file: str,
    split: str,
    level: SubdivisionLevel,
    input_files: list[str],
) -> SampleSelection: ...
```

`select_samples` is the one place where the samples are decided (see *Sample* in the [Domain model](domain-model.md)). It uses the [`musicorpus` python API](https://github.com/OmniOMR/musicorpus/blob/main/docs/python-api.md) to read the split and the subdivisions, and sorts the samples by page name and then by subdivision name, the order of [`samples.jsonl`](prediction-folder-structure.md#samplesjsonl). A sample is addressed by its `SampleId` everywhere; the same relative path (`{page}` or `{page}/{level}/{subdivision}`) locates it in the gold dataset, in `pages/` and in `metrics/*/diagnostics/`.

`PredictionManifest` is a dataclass of the fields of [`prediction.json`](prediction-folder-structure.md#predictionjson), with `load`, `save` and `validate`. Validation returns a list of problems, each naming its field, so that `musibench check` can print them all at once. `PredictionFolder` wraps a prediction folder: the path of a sample's predicted file, reading and writing a sample's `execution.json`, the list of binding folders in `metrics/`.


## Prediction

### Local models (`cli` runner)

`cli_runner.py` implements [Performing prediction with local models](performing-prediction-with-local-models.md):

1. Select the samples. With `--resume`, keep only those missing an output file.
2. Write `prediction.json` (unless resuming), with `created_at` and all options.
3. For each batch of `--batch-size` samples:
   1. Create a temporary folder and, in it, one folder per sample at its relative path, holding copies of the input files.
   2. Run the command with the sample folders appended, with `--timeout`, capturing the end of the error output. The command runs in a session of its own, so that a timeout or Ctrl+C kills the whole process tree (an adapter script and the model it started), not only the script.
   3. For each sample, move everything except the input files into `pages/{sample}/`, including subfolders, replacing what the folder held before (after `--resume`), and write `execution.json`: the duration of the call divided by the number of samples, and the error (exit code and the end of the error output) for samples missing an output.
   4. Delete the temporary folder.
4. Print the summary (complete samples, and missing outputs per file).

A sample's outputs are moved only after the call has ended, so an interrupted run leaves no half-written sample in `pages/`. The temporary folders are created under the system temporary directory, never in the dataset.

### Musibot (`musibot` runner)

`musibot_runner.py` implements [Performing prediction with Musibot](performing-prediction-with-musibot.md) on top of `MusibotClient.process_pages` of the [Musibot python client](https://github.com/OmniOMR/musibot/tree/main/components/python-client): the input files of each sample are sent as a Musibot page, at the paths the pipeline's signature expects, and all the files the pipeline wrote are downloaded into `pages/{sample}/`. The client already deletes the Musibot page afterwards, keeps `--concurrency` pages in flight, and waits out network trouble. The runner adds the mapping between samples and Musibot pages, and `execution.json`.

`signatures.py` decides from a pipeline's signature whether it can be used, at which level, with which inputs and outputs, as [Musibot signatures](musibot-signatures.md) specifies.

### `musibench check`

`check.py` checks a prediction folder without computing any metric: the manifest is valid, the dataset exists in the manifest's major version, and for each sample of the selection, which output files exist. A folder that fails these cannot be evaluated, and `musibench check` exits with an error listing every problem. Missing outputs are not such a problem: they are failures of the model, which evaluation counts. Unknown folders in `pages/` at the prediction's level (they are probably a mistake in the path or the split), files next to the outputs that the manifest does not declare (probably a wrong file name) and unreadable `execution.json` files are reported as warnings, but they are never an error, because intermediate outputs live there too. `predict` prints the same summary at its end, and `evaluate` runs the same check before it starts.


## Metrics

### The metric protocol

A metric is a class implementing the [Metrics API](metrics-api.md). Its declarations are class attributes, so the registry can list them without running anything:

```python
@dataclass(frozen=True)
class ValueSpec:
    name: str  # "NED", the key in values
    short_name: str  # "NED", the report's column
    unit: Literal["fraction", "seconds", "count"]
    better: Literal["lower", "higher"]


State = dict[str, Any]  # JSON-serializable; sums of numbers for every metric so far
Diagnostics = dict[str, Any]  # JSON-serializable


class MetricDeclaration(Protocol):
    NAME: str  # "omr-ned"
    VERSION: str  # "1.0.0", the implementation version
    KIND: Literal["comparison", "introspection"]
    GOLD_FILES: tuple[str, ...]
    PREDICTED_FILES: tuple[str, ...]
    VALUES: tuple[ValueSpec, ...]  # the first is the primary value
    DESCRIPTION: str
    SIZE_DESCRIPTION: str
    DEPENDENCIES: tuple[str, ...]  # distributions whose versions go to binding.json

    def merge(self, states: list[State]) -> State: ...
    def finalize(self, state: State) -> dict[str, float | None]: ...
    def size(self, state: State) -> float: ...


class Metric(MetricDeclaration, Protocol):
    def evaluate_sample(
        self, gold: Path, pred: Path | None
    ) -> tuple[State, Diagnostics | None]: ...
```

The pseudo-metrics *failures* and *time* are only a `MetricDeclaration`: they compare no files, and the evaluation computes their states itself. `metrics/base.py` provides a base class, `SumMetric`, whose `merge` adds up the numbers of the states key by key, nested dicts included, which is what every metric so far needs (all states are sums, see the [Metrics API](metrics-api.md#the-accumulator-interface)). A metric with a different state overrides it.

The optional report support, `render_sample` and `analyze`, are methods too. The report checks whether a metric has them.

**How a metric reports a problem.** `evaluate_sample` is called with `pred=None` when the predicted file is missing, and must then return the state of an empty prediction. Two exceptions tell the framework about the files:

- `PredictionUnreadable(message)`: the predicted file cannot be parsed. The framework calls `evaluate_sample(gold, None)` to get the state of an empty prediction, and records the sample as `failed`, `cannot parse`, with the message as its error.
- `GoldUnusable(message)`: the gold file exists, but the metric cannot evaluate it (TEDn on a score with several parts, OMR-NED on a gold score without parts, a gold file that does not parse). The sample is recorded as `skipped`, like a sample without the gold file.

Any other exception is a bug in the metric. It stops the evaluation with the traceback and the sample it happened on, rather than quietly counting as a failure of the model.

### The registry

`metrics/registry.py` lists the metrics by name, each with the module that implements it. It imports a metric's module only when the metric is used, so the declarations it needs for `musibench metrics` and for choosing bindings are in the metric modules' class attributes but the heavy libraries are imported in the methods. The pseudo-metrics *failures* and *time* are in the registry too, marked as always computed.

### Reference code

Where a reference implementation is a library, Musibench calls it: `musicdiff` (OMR-NED, CollabScore edit rates), `lmx`, `Levenshtein` and `zss`. Where it is a script in a research repository, the code Musibench needs is copied into `metrics/vendor/`, one subfolder per source, unchanged where possible, with a `README.md` naming the repository, the file and the commit (the same ones the metric's page names) and the license. The metric module then adapts it to the protocol. Keeping the copied code unchanged makes it easy to compare with the original, which is the claim the metric pages make.

Where a reference implementation cannot be installed in Musibench's environment at all (conflicting versions, a license incompatible with Apache-2.0, heavy dependencies), it runs as a separate program in a [metric environment](metric-environments.md) of its own, and the metric module talks to it through its command line.

| Metric | Reference code | How Musibench uses it |
| --- | --- | --- |
| OMR-NED | `musicdiff` (MIT) | dependency |
| CollabScore edit rates | `musicdiff`; the counting in `collabscore/dataset` (CC BY-NC-SA 4.0) | dependency; the counting is reimplemented from the [metric page](metrics/collabscore.md) (a list of operation names and a division), not copied |
| SER for LMX | `lmx`, `Levenshtein`; OLiMPiC and Zeus (MIT) | dependencies; the tokenization rules are a few lines, reimplemented |
| SER for kern | SMT (MIT) | the kern tokenization is vendored |
| TEDn | OLiMPiC `TEDn.py` and its helpers (MIT), on `zss` | vendored |
| MTN | COMREF converter and evaluator (GPL-3.0) | shelved, see the [MTN page](metrics/mtn.md#why-it-is-shelved) |


## Evaluation

`musibench evaluate` goes through these steps:

1. **Check** the prediction folder (as `musibench check`), and select the samples.
2. **Choose the bindings** (`bindings.py`): from `--metric`, or by default every metric computed by default (all but TEDn, see the registry) whose accepted predicted files include an output file of the manifest, with the same file name on the gold side, or the first gold file it accepts that the dataset has. *failures* gets one binding per output file, *header-normalization* one per MusicXML output file with MusicXML gold, *time* one for the prediction.
3. **Plan** (`plan.py`): for each binding, read its folder in `metrics/` if there is one. The binding is recomputed from scratch if its `metric_version` differs from the installed metric, or with `--recompute`. A binding comparing MusicXML with MusicXML is also recomputed from scratch if its `header_normalization_version` differs. Otherwise, hash the gold and the predicted file of every sample (SHA-256), and compute only the samples that are not in `samples.jsonl` or whose hashes changed.
4. **Compute** (`run.py`): *header-normalization* first (`header.py`), planned like any other binding and computed in the pool. It writes the normalized predicted files, and the MusicXML bindings then read those where they exist. Then the comparison bindings, as a flat list of *(binding, sample)* tasks in a `multiprocessing.Pool` with `--jobs` workers (a pool that can be terminated, so that Ctrl+C does not wait for the samples in progress; with `--jobs 1`, in the main process). A task returns one line of `samples.jsonl` and the diagnostics. The main process writes them as they finish. Then *failures*, which reads `execution.json`, the presence of the files and the parse errors just recorded by the other bindings, and *time*, which reads `execution.json`. Both are fast and run in the main process.
5. **Aggregate** (`aggregate.py`): merge the states per page, per score (by the `metadata.json` of the gold pages, read when the samples are selected) and for the split, compute the values and the distribution statistics, and write `aggregates.json`. A binding whose samples are all up to date still gets a new `aggregates.json` when the one on disk differs, e.g. because the metadata of the dataset changed.
6. **Print** the summary (`console.py`) and **build the report**.

**Writing as it goes.** While a binding is being computed, its `binding.json` says `"complete": false`, and each finished sample is appended to its `samples.jsonl` in the order the samples finish, so an interrupted evaluation keeps what it computed. When all samples of the binding are done, `samples.jsonl` is rewritten in sample order, `aggregates.json` is written, and `binding.json` gets `"complete": true`. Each file is written to a temporary name and renamed, so a reader never sees half a file. A report shows only complete bindings, and warns about the others.

**Workers import once.** A worker process imports a metric's libraries when it first evaluates a sample of that metric, and keeps them. music21 and musicdiff take about 0.3 s to import, which would double the time of an OMR-NED staff if it were paid for every sample. Tasks are submitted sorted by binding, so a worker mostly sees one metric at a time.

**Slow metrics.** TEDn can take minutes per system. The task list puts the largest samples (by the size of the gold file) first, so that a long sample does not start last and leave the other workers idle at the end.


## Report

`report/data.py` loads everything a report shows into one `ReportData` object: the manifest, the complete bindings with their `binding.json`, `samples.jsonl` and `aggregates.json`, the `execution.json` files, and the selection of samples. Each module in `report/sections/` takes `ReportData` and returns the HTML of one section of the [Report structure](report-structure.md). No section reads files on its own, so sections can be tested on a `ReportData` built in the test.

Which samples get a card is decided from `ReportData` (see [Samples to look at](report-structure.md#samples-to-look-at)). Only those samples are rendered, by the `render_sample` of the primary binding's metric, which gets the gold and predicted file (the normalized one, where the [invisible header normalization](invisible-header-normalization.md) changed it) and the sample's diagnostics. It returns the scores to render as MusicXML, and `rendering.py` renders the scores of all cards in one call of the MuseScore utilities of lmx, which start MuseScore once for the whole batch. Starting MuseScore takes seconds, so renderings are also cached in a temporary folder by the hash of the rendered MusicXML, and a report rebuilt after adding one metric renders only what is new. If MuseScore is not available, the cards show the input image and the values only, and the report's warnings say so.

`musibench evaluate` builds the report as its last step, and prints where it is.

The HTML is written to `reports/report.html`, with the CSS from `report/assets/report.css` and the images inlined. `pdf.py` then runs headless Chromium on it, as described in [File format](report-structure.md#file-format).


## Testing

**Fast unit tests** run in a few seconds with `pytest`. They use a fixture dataset in `tests/data/`: a few pages with staves, made-up images and small MusicXML files, generated by a script and committed, like the fixture datasets of Musicorpus. It includes the cases the code must handle: a page in no split, a split naming a page that is not on disk, a sample without an input file, a sample without a gold file, a page with no subdivisions at the level. Prediction folders for it are written by the tests, including broken ones (missing outputs, an unparseable file, a stale binding). The `cli` runner is tested with a tiny adapter script written in Python. The `musibot` runner is tested with a fake client object that stands in for `MusibotClient`.

**Reference tests** check the claim that Musibench's numbers are the reference implementations' numbers. For each metric, `tests/reference/{metric}/` holds a few pairs of gold and predicted files and the values the reference implementation gives on them, together with the commands that produced those values with the reference code (so that they can be produced again). Its scripts are named after the metric (`make_omr_ned_scores.py`, `compute_omr_ned_reference.py`), because mypy checks them as top-level modules, whose names must differ. The test computes the same values with Musibench and compares them exactly. These are the tests that the "plan a test that reproduces the reference implementation's numbers" TODO asks for, and each metric is merged together with its reference test. Slow ones (TEDn) are marked `slow` and run in CI, but can be skipped locally with `-m "not slow"`.

**End-to-end tests** run the CLI commands on the fixture dataset: `predict` with the test adapter, `check`, `evaluate` with all metrics, and check the files written, the printed summary and that `report.html` is a well-formed HTML document. The PDF and the MuseScore rendering are not tested in CI, because they need Chromium and MuseScore.


## Implementation order

Each step ends with something a user can run, and with its tests.

1. **Samples and manifests.** `workspace.py`, `samples.py`, `prediction/manifest.py`, `folder.py`, `check.py`, and the commands `musibench check` and `musibench metrics` (listing the registry, still empty). At the end, an `external` prediction written by hand can be checked.
2. **The local runner.** `cli_runner.py` and `musibench predict` for the `cli` runner, with `--resume`. At the end, Zeus can be run over a split through its adapter.
3. **Evaluation with OMR-NED.** (done) `evaluation/` complete, the metric protocol and registry, *failures*, *time* and OMR-NED with its reference test. At the end, `musibench evaluate` computes OMR-NED, prints the summary, and writes `metrics/`; evaluating again computes only what changed.
4. **Invisible header normalization.** (done) `evaluation/header.py`, the *header-normalization* pseudo-metric and its summary line, the normalization version in `binding.json`, with tests on made-up pairs where the [rule](invisible-header-normalization.md#the-rule) applies, does not apply and refuses. At the end, OMR-NED on OmniOMR staves is computed on normalized predictions.
5. **The report.** (done) `report/` without renderings first (all tables, charts, the PDF), then the cards with MuseScore renderings for OMR-NED.
6. **The other metrics**, one at a time, each with its reference test and its report support: CollabScore edit rates (shares `musicdiff_io.py` with OMR-NED; done), SER for LMX and for kern (done), TEDn (done).
7. **Musibot.** The signature rules (specified in [Musibot signatures](musibot-signatures.md)), `signatures.py`, `musibot_runner.py`, `musibench musibot-pipelines` and the `musibot` runner of `musibench predict` (done).

mAP for layout and objects comes after these, once its reference implementation is chosen. It is one more metric module and needs no change elsewhere: its diagnostics and renderings (boxes over the input image) fit the same protocol. If its reference implementation needs a [metric environment](metric-environments.md), that step builds the environment machinery too.


## Open questions

None at the moment.

A time limit per sample in evaluation was considered for TEDn, which takes minutes and gigabytes on large trees. It would have added a status that the [Prediction folder structure](prediction-folder-structure.md#samplesjsonl) does not define, and made the values depend on the speed of the machine. TEDn has a limit on the size of the gold part instead ([TEDn](metrics/tedn.md#limitations)), which bounds its time and memory and is the same on every machine. A metric found to need such a bound later gets its own, in its definition.
