# MTN metrics

The **MTN metrics** evaluate a transcription on three levels at once: which symbols were recognized, how the score's tree structure differs from the gold, and how accurately the matched notes are placed. They were designed with the **Music Tree Notation** (MTN) format in [A Unified Representation Framework for the Evaluation of Optical Music Recognition Systems](https://doi.org/10.1007/s10032-024-00485-8) (IJDAR 2024). MTN describes a score as it is laid out on paper, not as it sounds, and it has exactly one way to write each score. So two transcriptions can be compared directly, and the metrics say *what kind* of mistake a model makes, not only how many.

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
