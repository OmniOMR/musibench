# Metrics API

This page defines what a *Metric* (see [Domain model](domain-model.md)) must provide, how its results are aggregated, and how failures and timing fit in.


## What a metric declares

- **Name** — specific to the representation it compares: `ser-lmx`, `omr-ned`, `map-layout`, `map-coco-objects`. Never just `ser` or `recall`.
- **Implementation version** — bumped whenever the computed values may change, including changes in dependencies that affect the result (e.g. a new `musicdiff` or LMX version). Stored with every result, so stale results can be detected and comparisons refuse to mix versions.
- **Kind** — `comparison` (meant for comparing models, shown in comparisons by default) or `introspection` (meant for developing one model, e.g. SER for LMX).
- **Accepted files** — gold file names and predicted file names it can compare. E.g. OMR-NED accepts `transcription.musicxml`, `transcription.mei` and `transcription.krn` on both sides, in any combination. The concrete pair is chosen per evaluation by a *MetricBinding*.
- **Value names** — the named numbers it yields. One computation may yield several values, so that expensive computations run once (OMR-NED yields its total and the notes/context/lyrics variants from one `musicdiff` run; detection yields mAP50 and mAP50-95 from one matching).


## The accumulator interface

Each metric is defined by three functions over a metric-specific **state**:

```python
def evaluate_sample(gold: Path | None, pred: Path | None) -> tuple[State, Diagnostics]
def merge(states: list[State]) -> State
def finalize(state: State) -> dict[str, float]
```

- **`evaluate_sample`** compares one sample. `pred` is `None` when the predicted file is missing. Diagnostics are an optional per-sample artifact used by reports (e.g. the edit script, matched/unmatched boxes).
- **`merge`** combines states of many samples.
- **`finalize`** turns a state into the named values.

A per-sample value is `finalize` of that sample's state. A value for a group of samples (a page, the whole split) is `finalize(merge(...))` of the group's states — **micro-averaging**. Distribution statistics (median, percentiles, min/max, histograms) are computed over per-sample values. Reports must make clear which number is which: the headline number is micro-averaged, the distribution is per sample.

| Metric | State | Values |
| --- | --- | --- |
| SER | (edit count, gold token count) | edits / gold tokens |
| OMR-NED, TEDn | (edit cost, normalizer), summed | cost / normalizer (TODO: verify the normalizer against the `musicdiff`/collabscore and olimpic implementations) |
| Precision/recall/F1 | (tp, fp, fn) | P, R, F1 |
| Accuracy | (correct, total) | accuracy |
| mAP | per class: list of (score, is true positive) + gold count; merge concatenates | mAP50, mAP50-95 (recomputed from the merged lists) |
| *failures* | (failed, total) | failure count, failure rate |
| *time* | (seconds sum, timed samples, total samples) | total seconds, mean seconds per timed sample, timing coverage |


## Failures

A **failure** is a sample whose predicted file (for a given *MetricBinding*) is missing or cannot be parsed. Failures are per predicted file: a model that produces MusicXML but not LMX for a sample fails only the bindings reading LMX.

A failed sample counts as a **100% error**: the metric evaluates it as if the prediction were empty (SER: every gold token is a deletion; OMR-NED: the whole gold score must be inserted; detection: no boxes). Failed samples are never excluded — a user of the model would have to transcribe that sample manually. Because of micro-averaging, a failed sample increases the error proportionally to its size relative to the whole split.

In addition, the *failures* pseudo-metric counts them, and is computed for every predicted file of the prediction.


## Time

The *time* pseudo-metric reads `execution.json` (see [Prediction folder structure](prediction-folder-structure.md)). It is aggregated by summing. A sample without known timing does not count as zero; the metric reports what fraction of samples were timed. A failed sample contributes the time it actually used, if known.

Timing depends on hardware and, for Musibot, includes network and queuing overhead. Compare times only between predictions produced in the same environment.


## Samples without gold

A sample can be predicted (it has the input files), yet lack the gold file of a particular binding (e.g. some pages have MusicXML but not MEI). Such samples are excluded from that binding and counted as *skipped (no gold)* in the report. This is the only case where a sample is excluded.


## Planned metrics

- **OMR-NED** (`omr-ned`) — via [`musicdiff`](https://github.com/gregchapman-dev/musicdiff), with the notes/context/lyrics sub-variants defined in the [CollabScore paper](https://hal.science/hal-05545419v1/file/ICDAR_2026_Collabscore-3.pdf) (page 13), implemented in https://github.com/collabscore/dataset. Comparison metric.
- **TEDn** (`tedn`) — tree edit distance on MusicXML by Hajič et al., implemented in https://github.com/ufal/olimpic-icdar24. Comparison metric.
- **MTN metric** (`mtn`) — Music Tree Notation metric by Torras et al. (https://arxiv.org/pdf/2312.12908, https://github.com/CVC-DAG/comref-converter). Comparison metric.
- **SER for LMX** (`ser-lmx`) — gold `transcription.musicxml` is linearized to LMX inside the metric and compared against the predicted `transcription.lmx`. Introspection metric. The LMX version used for the gold linearization is pinned in the metric's implementation version; it must match the LMX version the model was trained with, otherwise the values are meaningless.
- **mAP50 / mAP50-95 for layout** (`map-layout`, on `layout.json`) and **for objects** (`map-coco-objects`, on `coco-object-detection.json`). Comparison metrics.
- **failures** (`failures`), **time** (`time`) — pseudo-metrics, always computed.
