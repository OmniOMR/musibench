# Metrics API

This page defines what a *Metric* (see [Domain model](domain-model.md)) must provide, how its results are aggregated, and how failures and timing fit in.


## What a metric declares

- **Name** — specific to the representation it compares: `ser-lmx`, `omr-ned`, `map-layout`, `map-coco-objects`. Never just `ser` or `recall`.
- **Implementation version** — bumped whenever the computed values may change, including changes in dependencies that affect the result (e.g. a new `musicdiff` or LMX version). Stored with every result, so stale results can be detected and comparisons refuse to mix versions.
- **Kind** — `comparison` (meant for comparing models, shown in comparisons by default) or `introspection` (meant for developing one model, e.g. SER for LMX).
- **Accepted files** — gold file names and predicted file names it can compare. E.g. OMR-NED accepts `transcription.musicxml`, `transcription.mei` and `transcription.krn` on both sides, in any combination. The concrete pair is chosen per evaluation by a *MetricBinding*.
- **Value names** — the named numbers it yields. One computation may yield several values, so that expensive computations run once (OMR-NED yields its total and the notes/context/lyrics variants from one `musicdiff` run; detection yields mAP50 and mAP50-95 from one matching).
- **Short names** — one per value, used as column names in reports and comparisons: `NED`, `NED-n`, `NED-c`, `NED-l`, `SER`, `mAP50`. See [Report structure](report-structure.md#metrics).
- **Direction** — for each value, whether lower or higher is better. Reports use it to sort worst first.
- **Description** — one sentence on what the metric measures, and what the *size* of a sample means for it (its normalizer: gold notes, gold tokens, gold boxes). Shown in the legend of every report.


## The accumulator interface

Each metric is defined by three functions over a metric-specific **state**:

```python
def evaluate_sample(gold: Path | None, pred: Path | None) -> tuple[State, Diagnostics]
def merge(states: list[State]) -> State
def finalize(state: State) -> dict[str, float | None]
def size(state: State) -> float
```

- **`evaluate_sample`** compares one sample. `pred` is `None` when the predicted file is missing. Diagnostics are an optional per-sample artifact used by reports (e.g. the edit script, matched/unmatched boxes).
- **`merge`** combines states of many samples.
- **`finalize`** turns a state into the named values. A ratio value is `None` when its normalizer is 0 (see [Samples without gold](#samples-without-gold)).
- **`size`** returns the normalizer of the first value (gold tokens; for OMR-NED the notation size of the gold and the predicted score together; gold boxes). Reports show it per sample and use it to break ties, so the reader sees how much a sample weighs in micro-averaging.

A per-sample value is `finalize` of that sample's state. A value for a group of samples (a page, the whole split) is `finalize(merge(...))` of the group's states — **micro-averaging**. Distribution statistics (median, percentiles, min/max) are computed over per-sample values. Reports must make clear which number is which: the headline number is micro-averaged, the distribution is per sample.

| Metric | State | Values |
| --- | --- | --- |
| SER | (edit count, gold token count) | edits / gold tokens |
| OMR-NED | (edit distance, gold notation size, predicted notation size), summed | edit distance / (gold size + predicted size) |
| TEDn | (edit cost, gold cost), summed | edit cost / gold cost |
| Precision/recall/F1 | (tp, fp, fn) | P, R, F1 |
| Accuracy | (correct, total) | accuracy |
| mAP | per class: list of (score, is true positive) + gold count; merge concatenates | mAP50, mAP50-95 (recomputed from the merged lists) |
| *failures* | (failed, total) | failure count, failure rate |
| *time* | (seconds sum, timed samples, total samples) | total seconds, mean seconds per timed sample, timing coverage |

The OMR-NED and TEDn normalizers were checked against the reference implementations:

- **OMR-NED** — `musicdiff` 6.0 (`Visualization.get_omr_ned`) divides the edit distance by the notation size of the gold *plus* the predicted score (`AnnScore.notation_size()` of each), not by the gold alone. Over a batch (`diff_ml_training`), it sums the three numbers over all files and divides once, which is the micro-averaging above. Because the predicted score is in the normalizer, OMR-NED is at most 100% (deleting everything and inserting everything costs exactly gold + predicted size), and an empty prediction gives exactly 100%. When both scores are empty, `musicdiff` returns 0.0; Musibench treats it as undefined, like any ratio with a normalizer of 0 (see [Samples without gold](#samples-without-gold)). The aggregates are the same either way.
- **TEDn** — the OLiMPiC implementation (`app/evaluation/TEDn.py` and `zeus/tedn_metric.py` in [olimpic-icdar24](https://github.com/ufal/olimpic-icdar24)) divides the tree edit cost by the *gold cost*: the cost of building the gold tree from a tree with only the root node. Over a dataset it sums the edit costs and the gold costs and divides once (micro-averaging). The normalizer depends only on the gold, so TEDn can exceed 100% when the model predicts a lot of extra content.


## Failures

A **failure** is a sample whose predicted file (for a given *MetricBinding*) is missing or cannot be parsed. Failures are per predicted file: a model that produces MusicXML but not LMX for a sample fails only the bindings reading LMX.

A failed sample counts as a **100% error**: the metric evaluates it as if the prediction were empty (SER: every gold token is a deletion; OMR-NED: the whole gold score must be inserted; detection: no boxes). Failed samples are never excluded — a user of the model would have to transcribe that sample manually. Because of micro-averaging, a failed sample increases the error proportionally to its size relative to the whole split.

In addition, the *failures* pseudo-metric counts them, and is computed for every predicted file of the prediction.


## Time

The *time* pseudo-metric reads `execution.json` (see [Prediction folder structure](prediction-folder-structure.md)). It is aggregated by summing. A sample without known timing does not count as zero; the metric reports what fraction of samples were timed. A failed sample contributes the time it actually used, if known.

Timing depends on hardware and, for Musibot, includes network and queuing overhead. Compare times only between predictions produced in the same environment.


## Samples without gold

A sample can be predicted (it has the input files), yet lack the gold file of a particular binding (e.g. some pages have MusicXML but not MEI). Such samples are excluded from that binding and counted as *skipped (no gold)* in the report.

This is the only case where a sample is excluded.

A sample can also have nothing to measure for a value, e.g. a staff without lyrics for the lyrics value of OMR-NED, whose lyrics normalizer is 0. There is no special case for this. The sample is merged like any other: it adds its cost (lyrics the model invented, if any) and a normalizer of 0. Only its own per-sample value is `None`, because a ratio with a normalizer of 0 is undefined. So it is left out of the distribution statistics, but not out of the aggregates. See [Report structure](report-structure.md#values-with-nothing-to-measure).


## Report support

Besides values, a metric may provide two optional functions that reports use (see [Report structure](report-structure.md)):

```python
def render_sample(gold: Path | None, pred: Path | None, diagnostics: Diagnostics) -> SampleView
def analyze(diagnostics: list[Diagnostics]) -> list[Table]
```

- **`render_sample`** draws one sample for the [Samples to look at](report-structure.md#samples-to-look-at) cards: images (PNG or SVG) and a short text summary of what the metric found wrong. OMR-NED uses `musicdiff`'s own visualization: `Visualization.mark_diffs` colors the differing notes in both music21 scores, the scores are written to MusicXML and rendered to PNG with the MuseScore utilities of the LMX library. SER for LMX aligns the gold and predicted token sequences. Detection metrics draw matched, missed and extra boxes over the input image.
- **`analyze`** builds the tables of [Metric-specific analyses](report-structure.md#metric-specific-analyses) from the diagnostics of all samples, e.g. the tokens most often involved in edits for SER, AP per class for mAP.

A metric without them still appears in all tables and charts. Its cards show only the input image and its values.


## Planned metrics

- **OMR-NED** (`omr-ned`) — via [`musicdiff`](https://github.com/gregchapman-dev/musicdiff), normalized as described [above](#the-accumulator-interface). Comparison metric. The notes/context/lyrics values are still to be defined, see [below](#the-notescontextlyrics-values).


### The notes/context/lyrics values

The [CollabScore paper](https://hal.science/hal-05545419v1/file/ICDAR_2026_Collabscore-3.pdf) (page 13) reports notes, context and lyrics values next to OMR-NED. `musicdiff` itself does not compute them. It only gives the list of edit operations, each with its name and cost (and `Visualization.get_edit_distances_dict` sums the costs per kind of edit, e.g. `wrong lyric OMR-ED`). The values are computed in the [CollabScore dataset repository](https://github.com/collabscore/dataset) (`diff_classes.py`, `MdiffScoreReport.metric` and `ScoreStats`), and they are **not** normalized edit distances:

- **Numerator** — the *number* of edit operations of the category, not their cost. A wrong syllable counts as 1 whether one letter or the whole word is wrong.
- **Denominator** — the *number* of gold elements of the category (gold notes and rests, gold extras, gold lyrics), not their notation size, and without the predicted score.
- **Categories** — fixed lists of operation names (`MdiffOp.VOICE_ITEM_OPS`, `CONTEXT_OPS`, `LYRICS_OPS`). They miss several operations that `musicdiff` 6.0 emits: the notes category has no `pitchnameedit`, `inspitch`, `delpitch`, `pitchtypeedit`, `editbeam`, tie, tuplet or grace-note edits (so a wrong pitch is not counted at all); the context category has no `extracontentedit`, `extrainfoedit`, `extradurationedit`, `extraoffsetedit` or `extrastyleedit`; the lyrics category has no `lyricidedit` or `lyricstyleedit`.
- **No gold lyrics** — the lyrics value is reported as `N/A`.
- **Aggregation** — values are computed per score only. There is no dataset-level value. The repository's results have one row per score, e.g. lyrics of `C006_0`: 25 operations over 182 gold lyrics = 13.74 %.
- **Range** — the value can exceed 100% (more operations than gold elements, e.g. many invented lyrics).

The general ideas behind the categories are in `docs/pages/explanations_metric.txt` of that repository. It names two possible ratios: of element counts ("the part of the score which must be edited") and of notation sizes ("the complexity of the correction effort"). The code implements only the first. The paper's own text could not be checked (the PDF host refuses automated downloads).

TODO: Decide what the `NED-n`, `NED-c` and `NED-l` values of Musibench are:

1. *Replicate CollabScore exactly* — numbers comparable with the paper, but they inherit the missing operations (wrong pitches are not counted) and they are not NEDs, so the `NED-` names would be misleading.
2. *Per-category NED (recommended)* — sum the `musicdiff` costs of the operations of the category, and divide by the notation size of the category's elements in gold plus prediction, exactly like the total. Each operation `musicdiff` emits is put into exactly one category, so the three numerators sum to the total edit distance. It is micro-averaged like the total, and a staff without lyrics needs no special case (see [Samples without gold](#samples-without-gold)). The numbers will not equal the paper's, and the report must say so.

Either way, the value names must say which definition they follow. If both are wanted, the CollabScore rates could be a separate comparison metric (`collabscore-edit-rate`), so that `omr-ned` stays a consistent family of NEDs.
- **TEDn** (`tedn`) — tree edit distance on MusicXML by Hajič et al., implemented in https://github.com/ufal/olimpic-icdar24. Comparison metric.
- **MTN metric** (`mtn`) — Music Tree Notation metric by Torras et al. (https://arxiv.org/pdf/2312.12908, https://github.com/CVC-DAG/comref-converter). Comparison metric.
- **SER for LMX** (`ser-lmx`) — gold `transcription.musicxml` is linearized to LMX inside the metric and compared against the predicted `transcription.lmx`. Introspection metric. The LMX version used for the gold linearization is pinned in the metric's implementation version; it must match the LMX version the model was trained with, otherwise the values are meaningless.
- **mAP50 / mAP50-95 for layout** (`map-layout`, on `layout.json`) and **for objects** (`map-coco-objects`, on `coco-object-detection.json`). Comparison metrics.
- **failures** (`failures`), **time** (`time`) — pseudo-metrics, always computed.
