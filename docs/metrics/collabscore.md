# CollabScore edit rates

The **CollabScore edit rates** say what part of a score must be corrected, separately for three categories of objects: notes, context (clefs, signatures, directions, …) and lyrics. They come with the [CollabScore dataset](https://github.com/collabscore/dataset), which proposes them as its benchmark metrics (see the [CollabScore paper](https://hal.science/hal-05545419v1/file/ICDAR_2026_Collabscore-3.pdf)). They are especially useful for vocal music, where errors in lyrics would disappear in a single number.

Musibench reproduces the code of the CollabScore repository exactly, including its choice of operations for each category. It uses the same `musicdiff` comparison as [OMR-NED](omr-ned.md), but counts something different. These are **not** normalized edit distances.

| | |
| --- | --- |
| Metric name | `collabscore-edit-rate` |
| Values | `CS-notes`, `CS-context`, `CS-lyrics` (lower is better, 0 % and more) |
| Kind | comparison |
| Gold files | `transcription.musicxml`, `transcription.mei`, `transcription.krn` |
| Predicted files | `transcription.musicxml`, `transcription.mei`, `transcription.krn` |
| Size of a sample | number of gold notes and rests (for `CS-notes`) |
| Reference implementation | [`collabscore/dataset`](https://github.com/collabscore/dataset), `diff_classes.py` and `csd_utils.py`, checked at commit `f6f2330`, on top of [`musicdiff`](https://github.com/gregchapman-dev/musicdiff) 6.0 |


## How it is computed

For one sample, as in `compare_single_score` of `csd_utils.py`:

1. **Parse both files** with music21 and **annotate them** with `musicdiff` at the detail level `AllObjects` (the default of the CollabScore script).
2. **Compute the list of edit operations** with `Comparison.annotated_scores_diff(predicted, gold)`, the same as for OMR-NED.
3. **Count the gold objects** of each category (`ScoreStats`): the annotated notes and rests (a chord counts as one), the extras, and the lyrics, over all bars of all parts.
4. **Count the operations** of each category (`MdiffScoreReport.sublist`). Each operation counts as 1, whatever its cost. The categories are these fixed lists of operation names (`MdiffOp` in `diff_classes.py`):

   | Category | Operations counted |
   | --- | --- |
   | notes | `noteins`, `notedel`, `headedit`, `dotins`, `dotdel`, `insbeam`, `delbeam`, `accidentins`, `accidentdel`, `accidentedit` |
   | context | `extrains`, `extradel`, `extrasymboledit` |
   | lyrics | `lyricins`, `lyricdel`, `lyricedit`, `lyricoffsetedit` |

5. **Divide** (`MdiffScoreReport.metric`):

   ```
   CS-notes   = notes operations   / gold notes and rests
   CS-context = context operations / gold extras
   CS-lyrics  = lyrics operations  / gold lyrics
   ```

Some consequences of this definition, which Musibench keeps so that its numbers equal CollabScore's:

- **Operations not in any list are not counted.** `musicdiff` 6.0 also emits `pitchnameedit`, `inspitch`, `delpitch`, `pitchtypeedit`, `editbeam`, tie, tuplet and grace-note edits (notes), `extracontentedit`, `extrainfoedit`, `extradurationedit`, `extraoffsetedit`, `extrastyleedit` (context) and `lyricidedit`, `lyricstyleedit` (lyrics). In particular, **a note with a wrong pitch does not count in `CS-notes`**. Wrong pitches are counted by [OMR-NED](omr-ned.md).
- **A small and a large error count the same.** A syllable with one wrong letter is 1 operation, the same as a completely wrong syllable.
- **The value can exceed 100 %**, because extra objects in the prediction add operations but not gold objects.


## Aggregation

The state of a sample is, for each category, *(number of operations, number of gold objects)*, stored in [`metrics/`](../prediction-folder-structure.md#samplesjsonl) as `{"notes": {"operations": 7, "gold": 81}, "context": {"operations": 1, "gold": 6}, "lyrics": {"operations": 0, "gold": 0}}`. A page or a split sums both and divides once (micro-averaging).

The CollabScore repository computes the rates **per score only** and has no dataset-level value. Musibench's per-sample values are equal to CollabScore's when a sample is a whole score. The page-level and split-level values are Musibench's extension, computed the same way as for every other metric.


## Edge cases

| Case | CollabScore | Musibench |
| --- | --- | --- |
| No gold lyrics | `N/A` | no per-sample value. Invented lyrics on such a sample still add their operations to page and split values. |
| No gold extras, or no gold notes | division by zero (only lyrics are guarded) | no per-sample value, the same as for lyrics |
| Predicted file missing or unparseable | the score is skipped with a printed error (`compare_collection` catches the exception) | failure, evaluated as an empty score: every gold object is deleted, 100 % |


## In the report

- **Sample cards** show the `musicdiff` marks, the same as for [OMR-NED](omr-ned.md#in-the-report).
- **Operations by name**: for each category, how often each operation occurred, the same as the per-score detail pages of the CollabScore repository.


## Citing

TODO: add the BibTeX entry of the CollabScore paper (ICDAR 2026) once it is published.
