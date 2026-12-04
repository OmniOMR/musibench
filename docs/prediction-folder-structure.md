# Prediction folder structure

A *Prediction* (see [Domain model](domain-model.md)) is a folder in the `predictions` folder of the Musibench workspace. This page defines its structure. It is an interface: a prediction produced outside Musibench (by your own script) can be evaluated by Musibench, as long as it follows this structure.


## The workspace

The workspace is the folder from which you run `musibench` (see [Setting up Musibench on your machine](setting-up-musibench-on-your-machine.md)):

```
musibench/
├── datasets/                   (gold Musicorpus datasets, set up by you)
│   ├── UFAL.OmniOMR/
│   └── ...
├── predictions/                (one folder per Prediction)
│   ├── my-zeus-snapshot__UFAL.OmniOMR__Staves__2026-12-04-135851/
│   └── ...
└── comparisons/                (one folder per Comparison)
    └── ...
```


## One prediction

```
my-zeus-snapshot__UFAL.OmniOMR__Staves__2026-12-04-135851/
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
├── metrics/                    (dense, machine-readable metric results)
└── reports/                    (human-readable reports)
```

The folder name is `{model name}__{dataset}__{level}__{timestamp}`. It is only for humans; the manifest is authoritative.

The structure is meant to be browsed when debugging, from the most aggregated to the most raw: start with a report in `reports/`, drill into the per-sample values in `metrics/`, and finally open the predicted files of the suspicious sample in `pages/` (its `execution.json` included).


### `prediction.json`

```json
{
    "musibench_version": "0.1.0",
    "model": {
        "name": "my-zeus-snapshot",
        "version": "2026-08-03-192253-e440",
        "runner": "musibot"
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

- **`model.runner`**: `musibot`, `cli`, or `external` (produced outside Musibench; the manifest was written by hand).
- **`subdivision_level`**: `Page`, `Staves`, `Grandstaves` or `Systems`.
- **`input_files`**: Gold files given to the model, as-is. They are not copied into the prediction.
- **`output_files`**: Files the model is expected to produce in each sample.


### `pages/`

Mirrors the gold dataset: a predicted file for a sample lives at the same relative path as the gold sample folder (`{page}/image.jpg` → `pages/{page}/transcription.musicxml`; `{page}/Staves/2/image.jpg` → `pages/{page}/Staves/2/transcription.musicxml`). Only output files are stored here, never inputs.

Files that Musicorpus does not define (such as `transcription.lmx`) are allowed.

A sample that should have been predicted (see *Sample* in [Domain model](domain-model.md)) but has no folder or misses an output file is a **failed** sample for that file. Musibench determines the samples from gold, not from this folder, so skipping a sample can never improve a score.


### `execution.json`

Optional, one per predicted sample, placed in the sample folder next to the predicted files (e.g. `pages/{page}/Staves/2/execution.json` beside `pages/{page}/Staves/2/transcription.musicxml`). It is treated like any other output of the model: it describes that one sample, it lives where the sample's data lives, and the *time* metric reads it as its input. It holds information about running the model on that sample:

```json
{
    "seconds": 1.73,
    "error": null
}
```

- **`seconds`**: Wall-clock time spent processing this sample. Omitted or `null` if unknown — which is not the same as `0`. The Musibot adapter fills it in automatically; for CLI and external models, the model (or your script) must write it.
- **`error`**: Human-readable error message if the model failed on this sample, otherwise `null`. Shown in reports, never used for scoring.

This file is a Musibench convention, not a part of the Musicorpus specification: it describes one run of a model, not the data.


### `metrics/`

TODO: Specify. The intent: one subfolder per *MetricBinding* (e.g. `omr-ned__transcription.mei__transcription.musicxml/`), with a file describing the binding and metric implementation version, a per-sample file (one line per sample: sample ID, metric state, values, link to diagnostics) and an aggregates file (values per page and for the whole split). Must be easy to read from a program — reports and comparisons are built only from these files.


### `reports/`

TODO: Specify. Human-readable compilations of `metrics/` (HTML, PDF).
