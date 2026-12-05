# MTN metrics

The **MTN metrics** evaluate a transcription on three levels at once: which symbols were recognized, how the score's tree structure differs from the gold, and how accurately the matched notes are placed. They were designed with the **Music Tree Notation** (MTN) format in [A Unified Representation Framework for the Evaluation of Optical Music Recognition Systems](https://doi.org/10.1007/s10032-024-00485-8) (IJDAR 2024). MTN describes a score as it is laid out on paper, not as it sounds, and it has exactly one way to write each score. So two transcriptions can be compared directly, and the metrics say *what kind* of mistake a model makes, not only how many.

> **Shelved.** MTN is not part of Musibench v1. This page documents how the metrics work and what Musibench would have to do, so that the work done so far is not lost. See [Why it is shelved](#why-it-is-shelved) and [What it takes to bring it back](#what-it-takes-to-bring-it-back).

| | |
| --- | --- |
| Metric name | `mtn` |
| Values | `MTN-TER`, `MTN-MNR`, `MTN-FPR` (lower is better); `MTN-PP`, `MTN-SP`, `MTN-DP` (higher is better) |
| Kind | comparison |
| Gold files | `transcription.musicxml`, `transcription.mei` |
| Predicted files | `transcription.musicxml`, `transcription.mei`, `transcription.mtn` |
| Size of a sample | number of nodes of the gold MTN tree |
| Reference implementation | [COMREF converter](https://github.com/CVC-DAG/comref-converter) `src/evaluate.py` and `comref_converter/eval/evaluator.py`, checked at commit `9a0d554` |


## How it is computed

Both files are converted to MTN with the COMREF translators (`TranslatorMXML`, `TranslatorMEI`), as `convert.py` does. An `.mtn` prediction is read as it is (`TranslatorXML`).

**Measures are evaluated one by one.** A measure is identified by *(score, part ID, measure number)*, where the measure number is the `number` attribute of the MusicXML `<measure>`. Only measures that exist in both files are compared (`SampleGroup.get_index` of both, intersected in `evaluate.py`). For each pair of measures, the evaluator (`Evaluator.update`) runs three tiers:

1. **Tier 1, symbols.** Both measures are turned into lists of tokens (`VisitorGetTokens`), and each token type gets true positives, false positives and false negatives from the counts (`min(pred, gold)`, `pred − gold`, `gold − pred`). Summed over all measures, this gives precision and recall per token type.
2. **Tier 2, structure.** Both measures are turned into trees (`VisitorToAPTED`). The tree edit distance is computed with APTED (`apted` 1.0.3, unit costs). Its edit mapping tells which notes and rests of the prediction correspond to which gold notes and rests, which gold notes are missing, and which predicted notes are extra.
3. **Tier 3, notes.** For every matched pair of notes, it checks whether the pitch (staff position), the staff and the onset (`delta`) are the same.

**Values**, from `Evaluator.summarise`:

| Value | Name in COMREF | Formula |
| --- | --- | --- |
| `MTN-TER` | `ter` — tree edit rate | Σ tree edit distance / Σ gold tree nodes |
| `MTN-MNR` | `mnr` — missing note ratio | gold notes without a match / gold notes |
| `MTN-FPR` | `fpr` — false positive rate | predicted notes without a match / predicted notes |
| `MTN-PP` | `pp` — pitch precision | matched notes with the right pitch / matched notes |
| `MTN-SP` | `sp` — staff precision | matched notes on the right staff / matched notes |
| `MTN-DP` | `dp` — delta (onset) precision | matched notes with the right onset / matched notes |

The number of gold tree nodes is counted by `VisitorCountNodes`. For example, a note counts as 2 nodes (note and notehead) plus one for each dot, accidental and modifier.

For the onset, COMREF truncates the difference to an integer before comparing it with zero (`int(time_difference) == 0`). So differences smaller than one unit of MTN's onset count as correct. Musibench keeps this.


## Aggregation

COMREF already accumulates everything over measures and divides at the end (`Evaluator` keeps running sums). Musibench does the same with samples. The state of a sample is the sums of its measures: tree edits, gold nodes, gold notes, predicted notes, unmatched gold notes, unmatched predicted notes, matched notes, and matched notes with the right pitch, staff and onset. A page or a split sums them and computes the values from the sums. So the value over a split is the value COMREF would report for all of its files evaluated at once.

In [`metrics/`](../prediction-folder-structure.md#samplesjsonl), the state is stored as `{"tree_edits", "gold_nodes", "gold_notes", "predicted_notes", "unmatched_gold_notes", "unmatched_predicted_notes", "matched_notes", "correct_pitch", "correct_staff", "correct_onset", "pitch_shift", "staff_shift", "onset_shift"}`, all of them sums (the onset shift as a fraction string, e.g. `"3/8"`, to stay exact). The per-token counts of tier 1 are stored in the sample's diagnostics.

The per-token precision and recall (tier 1) and the average pitch, staff and onset shifts are not values in tables. They are shown in the report's metric-specific analysis.


## Differences from the reference

- **Failures.** COMREF skips a file that cannot be loaded. Musibench evaluates a missing or unparseable prediction as an empty score: every gold measure counts as fully deleted (`MTN-TER` and `MTN-MNR` 100 %), so that a failure cannot improve the score.


## Why it is shelved

Checked in December 2026, at COMREF commit `9a0d554`:

- **The license.** The COMREF converter is GPL-3.0, and Musibench is Apache-2.0. Copying its code into Musibench, or importing it, would make Musibench as distributed a GPL-3.0 work. Running it as a separate program, in its own environment and through its command line, keeps the two programs separate, but see the next point.
- **Its command line does not give what Musibench needs.** `convert.py` (MusicXML or MEI to MTN) and `evaluate.py` work as separate programs: in a separate Python 3.12 environment, converting a file took about 0.1 s and evaluating a batch of 5 staves 0.2 s. But `evaluate.py` writes only ratios (TER per measure, the share of correct pitches per measure, and the values over everything it was given), while Musibench needs the sums of every sample to aggregate (see [Aggregation](#aggregation)). The sums exist inside the evaluator (`Evaluator.edits`, `total_length`, `matched_notes`, …), but getting them out needs code that imports COMREF, which would itself have to be GPL-3.0.
- **It is not a package.** COMREF is not on PyPI, its `setup.py` uses `distutils`, which Python 3.12 no longer has, and it does not install its scripts. It would have to be used from a clone of its repository.
- **Smaller issues found on the way.** The `--infmt` and `--outfmt` options of `convert.py` reject every value (the value is converted to the enum before it is checked against the list of strings), so the formats can only be inferred from the file extensions. The score ID inside an MTN file is the name of the source file, so `transcription.musicxml` files of different samples would collide in one evaluation unless they are copied to unique names first. And COMREF's MusicXML reader is stricter than music21's: two of six predicted pages with artificial errors (removed notes) did not convert (*Malformed beam structure*, *No NoteGroup is present in the stack*), so they would count as unparseable.


## What it takes to bring it back

The simplest way, with no GPL code in Musibench:

1. COMREF's `evaluate.py` gets an option to write the evaluator's sums for each input file (for example as JSON lines), upstream. Fixing `--infmt` and `--outfmt` at the same time would help.
2. Musibench runs COMREF as a [metric environment](../metric-environments.md): a clone of the repository at a pinned commit with its own virtual environment, called through its command line, one sample at a time.
3. The open questions below are settled with the author.

If the option cannot go upstream, a small driver script that prints the sums can live in a metric environment instead, licensed GPL-3.0 and kept apart from the Apache-licensed package (see [Metric environments](../metric-environments.md#driver-scripts)).


## Open questions

- **Measures missing from the prediction.** In COMREF, a gold measure with no predicted measure of the same number is left out of every value, so predicting fewer measures is not penalized. Decide with the author whether Musibench keeps this exactly, or counts such measures as deleted like failures.
- **Measure numbers at the staff level.** Measures are matched by their `number` attribute. Gold staves cut from a page may keep the page's numbering (starting at, say, 13), while a staff-level model numbers from 1, so no measures would match. Check how Musicorpus numbers measures in subdivisions, and decide whether to renumber both sides from 1 before matching.


## Citing

```bibtex
@article{torras2024comref,
  title   = {A Unified Representation Framework for the Evaluation of {Optical Music Recognition} Systems},
  author  = {Torras, Pau and Biswas, Sanket and Forn{\'e}s, Alicia},
  journal = {International Journal on Document Analysis and Recognition (IJDAR)},
  year    = {2024},
  doi     = {10.1007/s10032-024-00485-8},
}
```
