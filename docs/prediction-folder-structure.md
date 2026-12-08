# Prediction folder structure

A *Prediction* (see [Domain model](domain-model.md)) is a folder in the `predictions` folder of the Musibench workspace. This page defines its structure. It is an interface: a prediction produced outside Musibench (by your own script) can be evaluated by Musibench, as long as it follows this structure.


## The workspace

The workspace is the folder from which you run `musibench` (see [Setting up Musibench on your machine](setting-up-musibench-on-your-machine.md)):

```
musibench/
├── datasets/                   (gold Musicorpus datasets, set up by you)
│   ├── UFAL.OmniOMR/
│   └── ...
├── adapters/                   (your scripts wrapping local models, see below)
│   ├── zeus.sh
│   └── ...
├── predictions/                (one folder per Prediction)
│   ├── zeus-ayce-2026-08-03__UFAL.OmniOMR__Staves__2026-12-04-135851/
│   └── ...
└── metric-environments/        (separate environments of some metrics, created on request)
    └── ...
```

The `adapters` folder holds the scripts that adapt your local models to Musibench (see [Performing prediction with local models](performing-prediction-with-local-models.md)). Musibench only runs them when you name them in a command. The `metric-environments` folder holds the separate Python environments that some metrics run in, created by `musibench environments install` (see [Metric environments](metric-environments.md)). `datasets`, `adapters`, `predictions` and `metric-environments` are all git-ignored, so a clone of the Musibench repository can be used as a workspace without committing any of them.


## One prediction

```
zeus-ayce-2026-08-03__UFAL.OmniOMR__Staves__2026-12-04-135851/
├── prediction.json             (manifest: model, dataset, split, level, files)
├── pages/                      (predicted data, Musicorpus-shaped)
│   ├── {page name}/
│   │   └── Staves/
│   │       ├── 2/
│   │       │   ├── transcription.musicxml
│   │       │   ├── transcription.lmx
│   │       │   └── execution.json
│   │       └── 4/ ...
│   └── ...
├── metrics/                    (machine-readable metric results, see below)
└── reports/                    (human-readable reports)
```

The folder name is `{model name}__{dataset}__{level}__{timestamp}`. It is only for humans; the manifest is authoritative.

The structure is meant to be browsed when debugging, from the most aggregated to the most raw: start with a report in `reports/`, drill into the per-sample values in `metrics/`, and finally open the predicted files of the suspicious sample in `pages/` (its `execution.json` included).


### `prediction.json`

The manifest of the prediction: which model produced it, on which data, and which files it holds. Musibench writes it when it creates a prediction with `musibench predict`. For a prediction made outside Musibench, you write it yourself (see [External predictions](#external-predictions) below). It is written once and never changed afterwards. The only exception is resuming an interrupted prediction, which keeps the manifest as it is.

A prediction made from a local model (`cli` runner, see [Performing prediction with local models](performing-prediction-with-local-models.md)):

```json
{
    "musibench_version": "0.1.0",
    "model": {
        "name": "zeus-ayce-2026-08-03",
        "runner": "cli",
        "command": ["adapters/zeus.sh"],
        "batch_size": 32,
        "timeout": null
    },
    "dataset": {
        "name": "UFAL.OmniOMR",
        "version": "1.0"
    },
    "split": {
        "splits_file": "splits.json",
        "name": "test"
    },
    "subdivision_level": "Staves",
    "input_files": ["image.jpg"],
    "output_files": ["transcription.musicxml", "transcription.lmx"],
    "created_at": "2026-12-04T13:58:51Z"
}
```

A prediction made by a Musibot pipeline (`musibot` runner, see [Performing prediction with Musibot](performing-prediction-with-musibot.md)) differs only in `model`:

```json
    "model": {
        "name": "mzk-page-2",
        "runner": "musibot",
        "pipeline": {"name": "mzk-page", "version": "2"},
        "musibot_url": "https://quest.ms.mff.cuni.cz/musibot/",
        "concurrency": 4
    },
```

#### Fields

All fields are required unless the table says otherwise. Musibench ignores fields it does not know, so you can add your own (e.g. `"notes"` or `"model.checkpoint"`) to describe the prediction further.

| Field | Type | Meaning |
| --- | --- | --- |
| `musibench_version` | string | Version of Musibench that created the prediction. For `external` predictions, the version you wrote the manifest for. |
| `model.name` | string | Name of the model including its version, e.g. `zeus-ayce-2026-08-03`. Free-form, path-safe (letters, digits, `-`, `_`, `.`). It starts the prediction folder name and titles the report. For `musibot`, it defaults to `{pipeline name}-{pipeline version}`. |
| `model.runner` | string | How the prediction was produced: `cli`, `musibot`, or `external` (outside Musibench, with the manifest written by hand). |
| `model.command` | list of strings | `cli` only. The command as given to `musibench predict`, without the sample folders that Musibench appends. |
| `model.batch_size` | integer | `cli` only. How many samples were passed to one call. |
| `model.timeout` | number or `null` | `cli` only. Seconds after which a call was killed, `null` for no limit. |
| `model.pipeline` | object | `musibot` only. The `name` and `version` (string) of the Musibot pipeline or model. |
| `model.musibot_url` | string | `musibot` only. The deployment it ran on. The API token is never recorded. |
| `model.concurrency` | integer | `musibot` only. How many samples were in flight at once. |
| `dataset.name` | string | Folder name of the dataset in `datasets/`, e.g. `UFAL.OmniOMR`. |
| `dataset.version` | string | The `dataset_version` from the dataset's `musicorpus.json` at prediction time. Evaluation refuses a different major version and warns about a different minor version (see [Evaluating a prediction](evaluating-a-prediction.md#when-something-goes-wrong)). |
| `split.splits_file` | string | Splits file in the dataset root, `splits.json` or `splits.{variant}.json`. |
| `split.name` | string | Split within it, e.g. `test`. |
| `subdivision_level` | string | `Page`, `Staves`, `Grandstaves` or `Systems`. One prediction has one level. |
| `input_files` | list of strings | Gold files given to the model, e.g. `["image.jpg"]`. They are not copied into the prediction. Shown in the report; evaluation does not use them. |
| `output_files` | list of strings | Files the model is expected to produce in each sample. A sample missing one of them has failed for that file. Evaluation picks its metrics from these files. |
| `created_at` | string | When the prediction was started, in UTC, ISO 8601 (`2026-12-04T13:58:51Z`). |

Fields that do not apply to the runner (e.g. `model.command` for `musibot`) are left out, not set to `null`.

#### External predictions

For a prediction produced by your own script, write the manifest with `"runner": "external"` and without any runner-specific fields. The rest is the same as above:

```json
{
    "musibench_version": "0.1.0",
    "model": {
        "name": "my-model-2026-11-30",
        "runner": "external"
    },
    "dataset": {"name": "UFAL.OmniOMR", "version": "1.0"},
    "split": {"splits_file": "splits.json", "name": "test"},
    "subdivision_level": "Page",
    "input_files": ["image.jpg"],
    "output_files": ["transcription.musicxml"],
    "created_at": "2026-11-30T08:00:00Z"
}
```

Then run `musibench check` on the folder. It validates the manifest against this page and the dataset, and reports each problem with the field it concerns (see [Predictions produced without Musibench](performing-prediction-with-local-models.md#predictions-produced-without-musibench)).


### `pages/`

Mirrors the gold dataset: a predicted file for a sample lives at the same relative path as the gold sample folder (`{page}/image.jpg` → `pages/{page}/transcription.musicxml`; `{page}/Staves/2/image.jpg` → `pages/{page}/Staves/2/transcription.musicxml`). Only output files are stored here, never inputs.

Files that Musicorpus does not define (such as `transcription.lmx`) are allowed.

The folder may also hold **intermediate outputs at other subdivision levels**, e.g. the staff crops and staff transcriptions that a page-level pipeline produced on its way to the page-level result (`pages/{page}/Staves/3/transcription.musicxml` in a `Page`-level prediction). They are kept for inspection only. Evaluation reads only files at the prediction's `subdivision_level`, and these subdivisions are named by the model, so they need not correspond to the gold subdivisions of the same name.

A sample that should have been predicted (see *Sample* in [Domain model](domain-model.md)) but has no folder or misses an output file is a **failed** sample for that file. Musibench determines the samples from gold, not from this folder, so skipping a sample can never improve a score.


### `execution.json`

Optional, one per predicted sample, placed in the sample folder next to the predicted files (e.g. `pages/{page}/Staves/2/execution.json` beside `pages/{page}/Staves/2/transcription.musicxml`). It is treated like any other output of the model: it describes that one sample, it lives where the sample's data lives, and the *time* metric reads it as its input. It holds information about running the model on that sample:

```json
{
    "seconds": 1.73,
    "error": null
}
```

- **`seconds`**: Wall-clock time spent processing this sample. Omitted or `null` if unknown — which is not the same as `0`. For `cli` and `musibot` runners, Musibench fills it in automatically (for `cli`, it is the duration of the whole call, including model start-up, divided by the number of samples in the call). For `external` predictions, your script must write it if you want the *time* metric.
- **`error`**: Human-readable error message if the model failed on this sample, otherwise `null`. For `cli`, Musibench fills in the exit code and the end of the command's error output. Shown in reports, never used for scoring.

This file is a Musibench convention, not a part of the Musicorpus specification: it describes one run of a model, not the data.


### `metrics/`

The computed metric results, in a form meant to be read by programs. [Reports](report-structure.md) are built only from these files (with `prediction.json`, the `execution.json` files, and the gold and predicted files for the sample previews). Your own analysis can read them too.

One subfolder per *MetricBinding*:

```
metrics/
├── omr-ned__transcription.musicxml__transcription.musicxml/
│   ├── binding.json            (what was computed, with which version, and its value names)
│   ├── samples.jsonl           (one line per sample: status, state, values, fingerprints)
│   ├── aggregates.json         (state and values per page, per score and for the whole split)
│   └── diagnostics/            (optional, per-sample details for reports, mirrors pages/)
│       └── {page name}/
│           └── Staves/
│               └── 7/
│                   └── diagnostics.json
├── collabscore-edit-rate__transcription.musicxml__transcription.musicxml/
├── ser-lmx__transcription.musicxml__transcription.lmx/
├── header-normalization__transcription.musicxml/
│   ├── binding.json, samples.jsonl, aggregates.json
│   └── pages/                  (the normalized predicted files, only those that changed)
│       └── {page name}/
│           └── Staves/
│               └── 7/
│                   └── transcription.musicxml
├── failures__transcription.musicxml/
├── failures__transcription.lmx/
└── time/
```

**Folder names** are `{metric}__{gold file}__{predicted file}`. The pseudo-metric *failures* has no gold file and one folder per predicted file (`failures__{predicted file}`), *header-normalization* has one folder per predicted MusicXML file (`header-normalization__{predicted file}`, see [Invisible header normalization](invisible-header-normalization.md)), and *time* has one folder for the whole prediction (`time`). As with the prediction folder, the name is only for humans; `binding.json` is authoritative.

Each binding folder is written and replaced on its own, so evaluating with one more metric adds a folder and leaves the others untouched (see [Evaluating again](evaluating-a-prediction.md#evaluating-again)).

All files are UTF-8 JSON. Values are always stored as plain numbers in their unit (`0.1421`, not `14.21` or `"14.21 %"`); formatting is up to the reader.


#### `binding.json`

```json
{
    "metric": "omr-ned",
    "metric_version": "1.0.0",
    "kind": "comparison",
    "gold_file": "transcription.musicxml",
    "predicted_file": "transcription.musicxml",
    "description": "Normalized edit distance between the gold and the predicted score, computed by musicdiff.",
    "size_description": "notation size of the gold and the predicted score together",
    "values": [
        {"name": "NED", "short_name": "NED", "unit": "fraction", "better": "lower"}
    ],
    "dependencies": {"musicdiff": "6.0"},
    "header_normalization_version": "1.0.0",
    "musibench_version": "0.1.0",
    "evaluated_at": "2026-12-05T09:12:40Z",
    "complete": true
}
```

- **`metric`**, **`metric_version`**: The metric's name and implementation version (see [Metrics API](metrics-api.md#what-a-metric-declares)). A binding whose version differs from the installed metric is stale.
- **`kind`**: `comparison` or `introspection`.
- **`gold_file`**, **`predicted_file`**: The files the binding compares. `gold_file` is `null` for *failures* and *time*; `predicted_file` is `"execution.json"` for *time*.
- **`description`**, **`size_description`**, **`values`**: What the report's [Metrics](report-structure.md#metrics) legend shows. Each value has its `name` (the key in `values` below), `short_name` (the report's column name), `unit` (`fraction`, `seconds` or `count`) and `better` (`lower` or `higher`). Their order is the order of the report's columns.
- **`dependencies`**: Versions of the libraries the result depends on, for the record. A change that alters results is also a new `metric_version`.
- **`header_normalization_version`**: For a binding comparing MusicXML with MusicXML, the version of the [invisible header normalization](invisible-header-normalization.md#versions) its predicted files went through. A binding whose version differs from the installed one is stale, like one with a different `metric_version`. `null` for other bindings.
- **`evaluated_at`**: When the binding was last (re)computed.
- **`complete`**: `false` while the evaluation is running or after it was interrupted. Then `samples.jsonl` may lack some samples and `aggregates.json` may be missing. The next `musibench evaluate` continues from the samples already there.


#### `samples.jsonl`

One JSON object per line, one line per sample that should have been predicted (as decided from gold, see *Sample* in [Domain model](domain-model.md)), sorted by page name and then by subdivision. Lines are shown wrapped here:

```json
{"page": "bf5ef9ce-00ba-4c9f-bbb3-57e542354222_7fd45f59-d281-42ad-b2b4-079adc124746", "subdivision": "3",
 "status": "ok", "reason": null, "error": null,
 "state": {"edit_distance": 102, "gold_size": 90, "predicted_size": 52},
 "values": {"NED": 0.7183}, "size": 142,
 "diagnostics": "diagnostics/bf5ef9ce-00ba-4c9f-bbb3-57e542354222_7fd45f59-d281-42ad-b2b4-079adc124746/Staves/3/diagnostics.json",
 "gold_sha256": "9f2c…", "predicted_sha256": "41d7…"}
{"page": "dd8e642f-ff62-4b2a-b5a9-640fca0b3a52_1bc80148-4f7e-4304-881d-0ce336584db8", "subdivision": "7",
 "status": "failed", "reason": "cannot parse", "error": "XML syntax error: mismatched tag <measure> at line 412",
 "state": {"edit_distance": 184, "gold_size": 184, "predicted_size": 0},
 "values": {"NED": 1.0}, "size": 184, "diagnostics": null,
 "gold_sha256": "c03e…", "predicted_sha256": "77ab…"}
```

- **`page`**, **`subdivision`**: The sample. `subdivision` is `null` at the `Page` level. The level is the prediction's `subdivision_level`.
- **`status`**: `ok`, `failed` (the predicted file is missing or cannot be parsed) or `skipped` (the gold file is missing or the metric cannot evaluate it, see [Metrics API](metrics-api.md#samples-without-gold)).
- **`reason`**: `null` for `ok`; `missing file` or `cannot parse` for `failed`; `no gold` or `gold not usable` for `skipped`. `gold not usable` means the gold file exists but the metric cannot evaluate it, e.g. TEDn on a score with several parts.
- **`error`**: For `cannot parse` and `gold not usable`, the error message of the metric. `null` otherwise.
- **`state`**: The metric's state of this sample, as defined on the metric's page (e.g. [OMR-NED](metrics/omr-ned.md#aggregation)). A failed sample has the state of an empty prediction, so it can be merged like any other. A skipped sample has `null`, and is not merged.
- **`values`**: `finalize` of the state. A value is `null` when it has nothing to measure (see [Metrics API](metrics-api.md#samples-without-gold)). All values are `null` for a skipped sample.
- **`size`**: `size` of the state (see [Metrics API](metrics-api.md#the-accumulator-interface)). `null` for a skipped sample.
- **`diagnostics`**: Path of the sample's diagnostics file, relative to the binding folder, or `null` if the metric produced none.
- **`gold_sha256`**, **`predicted_sha256`**: SHA-256 of the gold and the predicted file at the time of evaluation, `null` for a file that does not exist. When either changes (a resumed prediction, a fixed annotation in a new minor version of the dataset), the next `musibench evaluate` recomputes this sample. Hashing the files is cheap compared to any metric.

The pseudo-metrics have the same lines. For *failures*, the state is `{"failed": 0 or 1, "samples": 1}`, the reason is that of the first binding that failed on the file, and `error` combines the error from `execution.json` with the parse errors of all bindings reading the file (`{"execution": "...", "omr-ned": "...", "tedn": "..."}`). For *time*, the state is `{"seconds": 1.73, "timed": 1, "samples": 1}` (`{"seconds": 0, "timed": 0, "samples": 1}` if the time is unknown, which is not the same as 0 seconds), and `predicted_sha256` is the hash of `execution.json`. Their states count the samples so that they add up like any other state.

For *header-normalization*, a sample is `ok` when its predicted file could be read, whether or not it was changed, `failed` when it is missing or is not XML (the comparison bindings record the same failure), and `skipped` without gold. The state is `{"clef": 1, "key": 1, "time": 0, "normalized": 1, "refused": 0, "samples": 1}`, counting what was rewritten (`clef` counts a sample once, even when it rewrote the clefs of two staves). Each line has one more field, `changes`, listing what was rewritten (`{"clef": {"1": "G2 → F4"}, "key": "0 → +2"}`, keyed by part and staff on several parts, `null` if nothing). When the sample could not be normalized (see [The rule](invisible-header-normalization.md#the-rule)), `refused` is 1 and `error` says why. The values are `normalized`, `clef`, `key`, `time` and `refused`, all counts.

A comparison binding that reads MusicXML compares the normalized file where there is one. Its `predicted_sha256` is still the hash of the model's own file in `pages/`: the normalized file follows from it, the gold and the normalization version.


#### `aggregates.json`

The merged states and their values, for every page, every score and the whole split. Written last, when all samples are done:

```json
{
    "split": {
        "samples": 260, "ok": 257, "failed": 3, "skipped": 0,
        "no_value": {"NED": 0},
        "state": {"edit_distance": 9431, "gold_size": 38722, "predicted_size": 27648},
        "values": {"NED": 0.1421},
        "distribution": {
            "NED": {"min": 0.0, "p10": 0.0183, "median": 0.1094, "p90": 0.3352, "max": 1.0}
        }
    },
    "pages": [
        {
            "page": "dd8e642f-ff62-4b2a-b5a9-640fca0b3a52_1bc80148-4f7e-4304-881d-0ce336584db8",
            "samples": 20, "ok": 18, "failed": 2, "skipped": 0,
            "no_value": {"NED": 0},
            "state": {"edit_distance": 1043, "gold_size": 1840, "predicted_size": 1480},
            "values": {"NED": 0.3142},
            "distribution": {
                "NED": {"min": 0.0312, "p10": 0.0587, "median": 0.2265, "p90": 1.0, "max": 1.0}
            }
        }
    ],
    "scores": [
        {
            "title_description": "Missa in C [Kyrie]",
            "author": null,
            "pages": [
                "dd8e642f-ff62-4b2a-b5a9-640fca0b3a52_1bc80148-4f7e-4304-881d-0ce336584db8",
                "e1543dc3-229d-43a0-9b3a-f9d17b89cf09_f698e5a2-4628-4b63-b003-96d60565e705"
            ],
            "samples": 24, "ok": 22, "failed": 2, "skipped": 0,
            "no_value": {"NED": 0},
            "state": {"edit_distance": 1121, "gold_size": 2032, "predicted_size": 1651},
            "values": {"NED": 0.3044},
            "distribution": {
                "NED": {"min": 0.0, "p10": 0.0412, "median": 0.1987, "p90": 0.9211, "max": 1.0}
            }
        }
    ]
}
```

- **`samples`**, **`ok`**, **`failed`**, **`skipped`**: Counts of the group's samples by status.
- **`no_value`**: For each value, how many evaluated (`ok` or `failed`) samples have `null` for it. This is the report's *no per-sample value* column.
- **`state`**, **`values`**: `merge` of the states of the group's `ok` and `failed` samples, and `finalize` of it: the micro-averaged values.
- **`distribution`**: For each value, statistics over the per-sample values that are not `null`: minimum, 10th percentile, median, 90th percentile and maximum. Percentiles use linear interpolation between the closest ranks (as `numpy.percentile` does by default).

Pages are listed in the order of `samples.jsonl`. At the `Page` level, each page is one sample, and its entry repeats that sample's values.

**`scores`** groups the pages by score (see *SampleGroup* in [Domain model](domain-model.md)): by the pair of `title_description` and `author` in the page's `metadata.json` in the gold dataset. Each field is a string, `null` (unknown, or missing, also when the page has no `metadata.json`) or `false` (not applicable). **`pages`** lists the pages of the score that have samples, in the order of `samples.jsonl`, and the scores are in the order of their first page. A dataset without `metadata.json` has a single score, `null` by `null`, equal to the split.

The metadata is read from the gold at every `musibench evaluate`. When it changes (a new minor version of the dataset), `aggregates.json` is written again, even if no sample is recomputed.


#### `diagnostics/`

Optional. Per-sample details that the metric's report support uses (see [Report support](metrics-api.md#report-support)): e.g. the list of edit operations with their location for OMR-NED, the aligned token sequences for SER. The folders mirror `pages/`, with one `diagnostics.json` per sample. Their content is defined by each metric and is not meant to be stable between metric versions.

Renderings (images of scores) are not stored here. They are made when the report is built, and only for the samples the report shows.


### `reports/`

Human-readable compilations of `metrics/`, rebuilt after every evaluation:

```
reports/
├── report.html        (self-contained: CSS and images embedded)
└── report.pdf         (report.html printed by headless Chromium, if available)
```

See [Report structure](report-structure.md) for what they contain and how they are built.
