# Metrics API

This page defines what a *Metric* (see [Domain model](domain-model.md)) must provide, how its results are aggregated, and how failures and timing fit in.


## What a metric declares

- **Name** — specific to the representation it compares: `ser-lmx`, `omr-ned`, `map-layout`, `map-coco-objects`. Never just `ser` or `recall`.
- **Implementation version** — bumped whenever the computed values may change, including changes in dependencies that affect the result (e.g. a new `musicdiff` or LMX version). Stored with every result and shown in reports, so stale results can be detected, and so that two reports can be checked to use the same versions before their numbers are compared.
- **Kind** — `comparison` (meant for comparing models with each other, e.g. in papers) or `introspection` (meant for developing one model, e.g. SER for LMX). Reports mark introspection values, and never sort by them when a comparison value exists.
- **Accepted files** — gold file names and predicted file names it can compare. E.g. OMR-NED accepts `transcription.musicxml`, `transcription.mei` and `transcription.krn` on both sides, in any combination. The concrete pair is chosen per evaluation by a *MetricBinding*.
- **Value names** — the named numbers it yields. One computation may yield several values, so that expensive computations run once (the CollabScore edit rates yield the notes, context and lyrics rates from one `musicdiff` run).
- **Short names** — one per value, used as column names in reports: `NED`, `CS-lyrics`, `SER`, `TEDn`. See [Report structure](report-structure.md#metrics).
- **Direction** — for each value, whether lower or higher is better. Reports use it to sort worst first.
- **Description** — one sentence on what the metric measures, and what the *size* of a sample means for it (its normalizer: gold tokens, gold notes, gold tree nodes). Shown in the legend of every report.


## The accumulator interface

Each metric is defined by three functions over a metric-specific **state**:

```python
def evaluate_sample(gold: Path | None, pred: Path | None) -> tuple[State, Diagnostics]
def merge(states: list[State]) -> State
def finalize(state: State) -> dict[str, float | None]
def size(state: State) -> float
```

- **`evaluate_sample`** compares one sample. `pred` is `None` when the predicted file is missing. Diagnostics are an optional per-sample artifact used by reports (e.g. the edit script, matched/unmatched boxes). Both the state and the diagnostics must be JSON-serializable, because they are stored in the prediction's [`metrics/`](prediction-folder-structure.md#metrics) folder. Each metric's page lists the fields of its state.
- **`merge`** combines states of many samples.
- **`finalize`** turns a state into the named values. A ratio value is `None` when its normalizer is 0 (see [Samples without gold](#samples-without-gold)).
- **`size`** returns the normalizer of the first value (gold tokens; for OMR-NED the notation size of the gold and the predicted score together; gold tree nodes). Reports show it per sample and use it to break ties, so the reader sees how much a sample weighs in micro-averaging.

A per-sample value is `finalize` of that sample's state. A value for a group of samples (a page, a score, the whole split) is `finalize(merge(...))` of the group's states — **micro-averaging**. Distribution statistics (median, percentiles, min/max) are computed over per-sample values. Reports must make clear which number is which: the headline number is micro-averaged, the distribution is per sample.

The supported metrics and their states (details on each metric's page, see [Supported metrics](#supported-metrics)):

| Metric | State | Values |
| --- | --- | --- |
| [OMR-NED](metrics/omr-ned.md) | (edit distance, gold notation size, predicted notation size) | edit distance / (gold size + predicted size) |
| [CollabScore edit rates](metrics/collabscore.md) | per category: (operations, gold objects) | operations / gold objects, for notes, context, lyrics |
| [SER](metrics/ser.md) | (edits, gold tokens) | edits / gold tokens |
| [TEDn](metrics/tedn.md) | (edit cost, gold cost) | edit cost / gold cost |
| *failures* | (failed, total) | failure count, failure rate |
| *time* | (seconds sum, timed samples, total samples) | total seconds, mean seconds per timed sample, timing coverage |
| *header-normalization* | (samples normalized, with a clef, key, time rewritten, refused, total samples) | the same counts |

All states are tuples of sums, so `merge` adds them up and `finalize` divides. Every reference implementation of these metrics aggregates over a dataset the same way, so Musibench's split-level values are the values the reference implementations report.


## Failures

A **failure** is a sample whose predicted file (for a given *MetricBinding*) is missing or cannot be parsed. Failures are per predicted file: a model that produces MusicXML but not LMX for a sample fails only the bindings reading LMX.

A failed sample counts as a **100% error**: the metric evaluates it as if the prediction were empty (SER: every gold token is a deletion; OMR-NED: the whole gold score must be inserted; detection: no boxes). Failed samples are never excluded — a user of the model would have to transcribe that sample manually. Because of micro-averaging, a failed sample increases the error proportionally to its size relative to the whole split.

In addition, the *failures* pseudo-metric counts them, and is computed for every predicted file of the prediction. Its values are `failed` (the number of failed samples) and `rate` (the failed share of the samples). A predicted file fails when it is missing, or when any binding reading it cannot parse it, including bindings computed by an earlier evaluation.


## Invisible headers

A metric comparing MusicXML with MusicXML gets the predicted file after the [invisible header normalization](invisible-header-normalization.md): where the gold and the prediction both have an invisible clef, key or time signature at the start of a part, the prediction's is rewritten to the gold's. The metric itself does nothing about it, and receives the path of the normalized file as `pred`. Other pairs of files are never normalized.


## Time

The *time* pseudo-metric reads `execution.json` (see [Prediction folder structure](prediction-folder-structure.md)). It is aggregated by summing. A sample without known timing does not count as zero; the metric reports what fraction of samples were timed. A failed sample contributes the time it actually used, if known. Its values are `total` (seconds, over the timed samples), `mean` (seconds per timed sample) and `timed` (the timed share of the samples).

Timing depends on hardware and, for Musibot, includes network and queuing overhead. Compare times only between predictions produced in the same environment.


## Samples without gold

A sample can be predicted (it has the input files), yet lack the gold file of a particular binding (e.g. some pages have MusicXML but not MEI). Such samples are excluded from that binding and counted as *skipped (no gold)* in the report.

The same holds for a gold file that exists but that the metric cannot evaluate, e.g. a score with several parts for [TEDn](metrics/tedn.md), or a gold file that cannot be parsed. The metric raises `GoldUnusable`, and the sample is skipped with the reason *gold not usable* (see [Architecture](architecture.md#the-metric-protocol)). The gold is the dataset's responsibility, not the model's, so such a sample is not a failure of the model.

These are the only cases where a sample is excluded.

A sample can also have nothing to measure for a value, e.g. a staff without lyrics for the lyrics rate of the [CollabScore edit rates](metrics/collabscore.md), whose number of gold lyrics is 0. There is no special case for this. The sample is merged like any other: it adds its errors (lyrics the model invented, if any) and a normalizer of 0. Only its own per-sample value is `None`, because a ratio with a normalizer of 0 is undefined. So it is left out of the distribution statistics, but not out of the aggregates. See [Report structure](report-structure.md#values-with-nothing-to-measure).


## Report support

Besides values, a metric may provide two optional functions that reports use (see [Report structure](report-structure.md)):

```python
def render_sample(gold: Path, pred: Path | None, diagnostics: Diagnostics | None) -> SampleView
def analyze(diagnostics: list[Diagnostics]) -> list[Table]
```

- **`render_sample`** draws one sample for the [Samples to look at](report-structure.md#samples-to-look-at) cards. A `SampleView` holds figures, each with a caption, and a few lines of text saying what the metric found wrong. A figure is an image (PNG or SVG), a **score to render**: a MusicXML document that the report renders with MuseScore, or a **token alignment**: two token sequences aligned pair by pair, each pair marked as equal, substituted, deleted or inserted, which the report lays out as wrapping text. The metric does not start MuseScore itself, because the report renders the scores of all cards in one MuseScore run, which takes seconds rather than seconds per score. OMR-NED and the CollabScore edit rates use `musicdiff`'s own visualization: `Visualization.mark_diffs` colors the differing objects in both music21 scores, which are written to MusicXML as scores to render. SER aligns the gold and predicted token sequences. Detection metrics draw matched, missed and extra boxes over the input image.
- **`analyze`** builds the tables of [Metric-specific analyses](report-structure.md#metric-specific-analyses) from the diagnostics of all samples, e.g. the tokens most often involved in edits for SER, AP per class for mAP. A `Table` has a title, column names, rows of cells and an optional note below it.

A metric without them still appears in all tables and charts. Its cards show only the input image and its values.


## Supported metrics

Each metric has its own page. The page explains exactly how the metric is computed and aggregated, which reference implementation Musibench follows (repository, file and commit), and where Musibench differs from it (usually only in handling failures):

- [OMR-NED](metrics/omr-ned.md) (`omr-ned`) — comparison metric, via [`musicdiff`](https://github.com/gregchapman-dev/musicdiff).
- [CollabScore edit rates](metrics/collabscore.md) (`collabscore-edit-rate`) — comparison metric, as in the [CollabScore dataset](https://github.com/collabscore/dataset).
- [Symbol Error Rate](metrics/ser.md) (`ser-lmx`, `ser-kern`) — introspection metrics, as in [OLiMPiC](https://github.com/ufal/olimpic-icdar24)/[Zeus](https://github.com/OmniOMR/zeus) and the [Sheet Music Transformer](https://github.com/antoniorv6/SMT).
- [TEDn](metrics/tedn.md) (`tedn`) — comparison metric, as in [OLiMPiC](https://github.com/ufal/olimpic-icdar24).
- **failures** (`failures`), **time** (`time`) — pseudo-metrics, always computed. Described above.
- **header-normalization** (`header-normalization`) — pseudo-metric, computed for every predicted MusicXML file that has MusicXML gold, before the metrics that read it. It does not measure the model: it records how its invisible headers were matched to the gold's. See [Invisible header normalization](invisible-header-normalization.md).

Shelved: the [MTN metrics](metrics/mtn.md) (`mtn`), as in the [COMREF converter](https://github.com/CVC-DAG/comref-converter); the page says why.

Planned: **mAP50 / mAP50-95 for layout** (`map-layout`, on `layout.json`) and **for objects** (`map-coco-objects`, on `coco-object-detection.json`). TODO: choose the reference implementation.
