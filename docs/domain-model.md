# Domain model

The domain model of Musibench is the following:

```mermaid
---
config:
    class:
        hideEmptyMembersBox: true
---
classDiagram
    direction TB

    class Dataset
    class SubdivisionLevel
    class Model
    class Metric
    class DatasetSplit
    class MusicorpusPage
    class Sample
    class Prediction
    class SamplePrediction
    class SampleGroup
    class Evaluation
    class MetricBinding
    class MetricValue
    class Report
    class Comparison

    %% Each edge is written with the upper concept on the left,
    %% so the layout reads top-down: gold data and models first,
    %% then prediction, then evaluation, then comparison.

    %% gold data
    Dataset "1" *-- "*" DatasetSplit
    Dataset "1" *-- "*" MusicorpusPage
    DatasetSplit "*" --> "*" MusicorpusPage
    MusicorpusPage "1" *-- "*" Sample
    SubdivisionLevel "1" <-- "*" Sample

    %% prediction
    Model "1" <-- "*" Prediction
    DatasetSplit "1" <-- "*" Prediction
    SubdivisionLevel "1" <-- "*" Prediction
    Prediction "1" *-- "*" SamplePrediction
    Sample "1" <-- "*" SamplePrediction

    %% evaluation
    Prediction "1" *-- "1" Evaluation
    Evaluation "1" *-- "*" MetricBinding
    Metric "1" <-- "*" MetricBinding
    MetricBinding "1" *-- "*" MetricValue
    Evaluation "1" *-- "*" Report
    Sample "*" <-- "*" SampleGroup
    SampleGroup "1" <-- "*" MetricValue

    %% comparison
    Evaluation "2..*" <-- "*" Comparison
```

> **Reading the diagram:** a diamond marks the owner: the class at the diamond end is composed of the class at the other end. A plain arrow marks a reference: the class at the arrowhead is referred to by the class at the other end. Upper concepts are placed above the concepts that depend on them.


## Gold data

**Dataset** is one [Musicorpus](https://github.com/OmniOMR/musicorpus) dataset (a filesystem folder with gold data). Its identity is its folder name (e.g. `UFAL.OmniOMR`) together with its `dataset_version` from `musicorpus.json`. Results computed on different major versions of a dataset are not comparable (a major version bump means changed splits or samples).

**DatasetSplit** is a named subset of the pages of a *Dataset*, defined by a splits file in the dataset root. It is identified by the splits file (`splits.json` or an alternative `splits.{variant}.json`) and the split name within it. By default, we evaluate on the `test` split of the default `splits.json` file. That is what we mean when we say "we evaluate on a dataset". Since alternative splits files may share pages, one page may belong to many splits.

**MusicorpusPage** is one page of a Musicorpus dataset. See the [Musicorpus](https://github.com/OmniOMR/musicorpus) specification. It's a folder with data in a specific format.

**SubdivisionLevel** is a level at which you can look at data in a Musicorpus dataset. It is one of `Page`, `Staves`, `Grandstaves`, `Systems` — the levels Musicorpus 1.0 defines (the folder names, and the `SUBDIVISION_KINDS` of the `musicorpus` python package). Measure-level and score-level subdivisions are deliberately left out until Musicorpus defines them (see [Rough edges](rough-edges.md)); the design must not prevent adding them.

**Sample** is the unit Musibench evaluates: one *MusicorpusPage* viewed at one *SubdivisionLevel*, identified by the triple *(page name, level, subdivision name)*, e.g. `(5026306-p5, Grandstaves, 1)` or `(CEDOC_CMM_1.5.1_0081.001, Page, —)`. It corresponds to `musicorpus.Sample` (a `Page` or a `Subdivision`). Which samples take part in a *Prediction* is always decided from the **gold** data: all samples at the chosen level, within pages of the chosen split, whose gold folder contains all the model's input files. Samples outside this set are not predicted, and their absence is reported (e.g. "OlimpicScanned has no page-level samples").


## Prediction

**Model** is an OMR system capable of reading music notation (or some aspect of it). For the purposes of Musibench, it does not matter if it is a single neural network, a pipeline of many, or a designed and programmed computer-vision system. We call it all a *Model*. It is identified by a single name that includes its version, e.g. `zeus-ayce-2026-08-03` (for Musibot models, derived from the pipeline name and version). It is a black box that is run **once per *Sample***: it receives some files of the gold sample folder, as-is, and writes new files into the same sample-relative paths (say `image.jpg` → `transcription.musicxml`). A *Model* never crosses subdivision levels (see [Who are the users](who-are-the-users.md#observations)). A model may be deployed locally (run via its CLI) or remotely at Musibot (run via the built-in Musibot adapter).

> Musibench intentionally does not adopt Musibot's *Signature* machinery. A Musibench *Model* always maps one sample onto the same sample, so its "signature" degenerates to *(subdivision level, input file names, output file names)* with no slots. The Musibot adapter translates this into Musibot's slot patterns (`Staves/{s}/image.jpg` → `Staves/{s}/transcription.musicxml`).

**Prediction** is what a *Model* produces on the output, for a whole *DatasetSplit*, at one *SubdivisionLevel*. It's a filesystem folder (see [Prediction folder structure](prediction-folder-structure.md)). A *Prediction* is defined by:

- the *Model* (its name, and how it is run: `musibot`, `cli`, or `external` when the prediction was produced outside Musibench),
- the *DatasetSplit* (dataset name, dataset version, splits file, split name),
- the *SubdivisionLevel*,
- the input file names (e.g. `image.jpg`, or an image variant such as `image.distorted.jpg`) — always files of the gold sample, unmodified,
- the expected output file names (e.g. `transcription.musicxml`, `transcription.lmx`).

These are recorded in the `prediction.json` manifest in the prediction folder. The manifest is the contract between whoever produced the prediction and the evaluation: a *Prediction* produced outside Musibench (by a researcher's own script) is evaluated the same way as one produced by Musibench — the researcher just writes the manifest by hand. A *Prediction* is created once and does not change afterwards (except for being completed, if its creation was interrupted).

**SamplePrediction** is the output of the *Model* for one *Sample*: the predicted files, plus optional execution information (wall-clock time, error message). When running a model, Musibench stages only the declared input files for the model, so the model cannot read gold data it is supposed to predict.


## Evaluation

**Metric** is a calculation comparing gold data with predicted data. *Metric* refers to that abstract calculation, not the specific number. Its name must be specific with respect to the representation it compares (`SER for LMX`, `mAP50 for layout`, not just `SER` or `mAP`). It declares which gold and which predicted file names it accepts, it has an implementation version, and it is either a *comparison* metric (meant for comparing models) or an *introspection* metric (meant for development of one model). One computation may yield several named values (e.g. the [CollabScore edit rates](metrics/collabscore.md) yield the notes, context and lyrics rates from a single `musicdiff` run). There are also two pseudo-metrics, *failures* and *time*, that read the *SamplePrediction* itself rather than comparing it against gold. See [Metrics API](metrics-api.md).

**MetricBinding** is a *Metric* applied to a concrete pair of files: *(metric, gold file name, predicted file name)*, e.g. *(OMR-NED, `transcription.mei`, `transcription.musicxml`)*. It is needed because one metric can compare different file types, and one prediction can contain several outputs.

**Evaluation** is the analysis of one *Prediction*: the *MetricBindings* computed on it, their *MetricValues*, and the *Reports* compiled from them. It lives inside the prediction folder (`metrics/` and `reports/`) and is built up incrementally — each run of `musibench evaluate` adds or recomputes some *MetricBindings* and does not touch the others. Results are recorded together with the metric implementation version, so stale results can be detected. (There is deliberately no "evaluation setup" entity: a request to evaluate is a command, nothing persists it as a whole.)

**SampleGroup** is a set of *Samples* whose metric results are aggregated together. Musibench defines these groups: each single sample, each page (all samples of one page — useful for staff-level models), and the whole split. Aggregation over a group is micro-averaging: the per-sample metric states are merged and only then turned into values.

**MetricValue** is the result of one *MetricBinding* on one *SampleGroup*, owned by that *MetricBinding*: the metric's state plus the named values derived from it. Per-sample values may also carry diagnostics (e.g. the edit script) used by *Reports*.

**Report** is a human-readable document (HTML or PDF) arranging all the computed *MetricValues* in an understandable form (starting with aggregates, looking at per-sample results, then median, extremes, visualizations).

**Comparison** puts side by side two or more *Evaluations* that are compatible: same dataset name and major version, same split, same *SubdivisionLevel*, and the same *MetricBindings* computed with the same metric versions. It produces a table of split-level values (comparison metrics only, by default) and, because samples are aligned, the per-sample differences between models (where does model A beat model B the most). It only reads existing *Evaluations*; it computes nothing new.
