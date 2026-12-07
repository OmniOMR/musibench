# CollabScore edit rates

The **CollabScore edit rates** say what part of a score must be corrected, separately for three categories of objects: notes, context (clefs, key and time signatures) and lyrics. They come with the [CollabScore dataset](https://github.com/collabscore/dataset), which proposes them as its benchmark metrics (see the [CollabScore paper](https://hal.science/hal-05545419v1/file/ICDAR_2026_Collabscore-3.pdf)). They are especially useful for vocal music, where errors in lyrics would disappear in a single number.

Musibench reproduces the code of the CollabScore repository exactly, including its choice of operations for each category and its `musicdiff` detail level. Run with the `musicdiff` version CollabScore used, it reproduces their published result for score `C006_0` operation by operation. Musibench itself uses `musicdiff` 6.0, which differs from it by one operation on that score (see [Verification](#verification) and [`musicdiff` version](#musicdiff-version)). It uses `musicdiff` like [OMR-NED](omr-ned.md), but compares fewer kinds of objects and counts something different. These are **not** normalized edit distances.

| | |
| --- | --- |
| Metric name | `collabscore-edit-rate` |
| Values | `CS-notes`, `CS-context`, `CS-lyrics` (lower is better, 0 % and more) |
| Kind | comparison |
| Gold files | `transcription.musicxml`, `transcription.mei`, `transcription.krn` |
| Predicted files | `transcription.musicxml`, `transcription.mei`, `transcription.krn` |
| Size of a sample | number of gold notes and rests (for `CS-notes`) |
| Reference implementation | [`collabscore/dataset`](https://github.com/collabscore/dataset), `diff_classes.py` and `csd_utils.py`, checked at commit `f6f2330`; published results made at commits `9129dff` and `0d5e738` (February 2026) with [`musicdiff`](https://github.com/gregchapman-dev/musicdiff) 5.1; Musibench uses `musicdiff` 6.0 |


## How it is computed

For one sample, as in `compare_single_score` of `csd_utils.py`:

1. **Parse both files** with music21, the same way as for [OMR-NED](omr-ned.md#how-it-is-computed), and **annotate them** with `musicdiff` at the detail level `NotesAndRests | Signatures | Lyrics`. This is the level of the published results (`csd_utils.py -d notesandrests signatures lyrics`), not the script's default `allobjects`: only this level reproduces the published gold counts and operations. It compares notes and rests (pitches, note heads, dots, accidentals, and beams and tuplets as part of the note), clefs, key and time signatures, and lyrics. It does not compare ties, articulations, ornaments, directions, barlines or slurs.
2. **Compute the list of edit operations** with `Comparison.annotated_scores_diff(predicted, gold)`, the same as for OMR-NED.
3. **Count the gold objects** of each category (`ScoreStats`): the annotated notes and rests (a chord counts as one), the extras (at this detail level: clefs, key and time signatures), and the lyrics, over all bars of all parts.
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

- **A wrong pitch counts as two operations.** `musicdiff` aligns the notes of a measure and reports a note with a different pitch as a deleted note and an inserted note (`notedel` + `noteins`), both in the notes list. The same holds for a wrong octave. A missing or extra accidental is one operation.
- **Operations not in any list are not counted.** The most important are measure insertions and deletions (`insbar`, `delbar`). `musicdiff` reports a whole missing or extra measure as one such operation, without listing its notes, so **the notes of a missing measure do not count in `CS-notes`** (they do count in [OMR-NED](omr-ned.md), with the measure's full notation size). The same holds for a whole missing or extra part (`inspart`, `delpart`).
- **A wrong key or time signature is not counted.** `musicdiff` reports a key signature with another number of sharps or flats, or a time signature with other numbers, as `extrainfoedit`, which is in no list. `CS-context` counts only a clef with another symbol (`extrasymboledit`) and a missing or extra clef, key or time signature (`extradel`, `extrains`). The accidentals that a wrong key signature makes the notes display do count in `CS-notes`. This is the same in `musicdiff` 5.1 and 6.0.
- **The others are rare at this detail level:** `editbeam`, tuplet and grace-note edits, `extracontentedit`, and `lyricnumedit` and `lyricidedit` (verse numbers and names).
- **A small and a large error count the same.** A syllable with one wrong letter is 1 operation, the same as a completely wrong syllable.
- **The value can exceed 100 %**, because extra objects in the prediction add operations but not gold objects.


## Verification

The CollabScore repository stores its per-score results in `results/{score}_report.json`. Recomputing them from the files committed together with them:

| Score | Published | Recomputed, musicdiff 5.1 or 5.2, `NotesAndRests \| Signatures \| Lyrics` | Recomputed, musicdiff 6.0, same level |
| --- | --- | --- | --- |
| `C006_0` (commit `9129dff`) | cost 82, 39 operations | **identical**: cost 82, 39 operations, every operation count the same, gold notes/context/lyrics 801/56/182 | cost 76, 38 operations: one `extradel` fewer (`CS-context` 2 instead of 3 operations) |
| `C009_0` (commit `0d5e738`) | cost 630, 212 operations | closest with the files of commit `b2348b8`: cost 606, 203 operations | cost 594, 203 operations |

`C009_0` matches no committed version of its files, so it was probably computed from files that were never committed. The other three published scores were not recomputed: they are larger, and `C009_0` already shows that their files cannot be identified.

The current CollabScore code does not run on `musicdiff` 6.0, which replaced the operation tuples with `DiffOperation` objects (`TypeError: 'DiffOperation' object is not subscriptable` in `csd_utils.py`). Musibench reads the operation names from `DiffOperation.name` instead; on 87 OmniOMR test samples, its counts were identical to the CollabScore classes run on `musicdiff` 5.1.

Musibench's reference test, in `tests/reference/collabscore-edit-rate/`, keeps checking this. Its made-up pairs each target one rule of this page (a wrong pitch, a wrong accidental, a chord, a missing measure, more predicted notes than gold ones, a wrong clef, key and time signature, edited and invented lyrics, a piano staff, gold in MEI and \*\*kern), and its expected values are computed by the classes of `diff_classes.py` (commit `f6f2330`) on the operations of `musicdiff` 6.0. Musibench gets the same counts of operations and gold objects for every pair, and the same rates as `MdiffScoreReport.metric`. The operation names of these pairs are the same in `musicdiff` 5.1.


## Aggregation

The state of a sample is, for each category, *(number of operations, number of gold objects)*, stored in [`metrics/`](../prediction-folder-structure.md#samplesjsonl) as `{"notes": {"operations": 7, "gold": 81}, "context": {"operations": 1, "gold": 6}, "lyrics": {"operations": 0, "gold": 0}}`. A page or a split sums both and divides once (micro-averaging).

The CollabScore repository computes the rates **per score only** and has no dataset-level value. Musibench's per-sample values are equal to CollabScore's when a sample is a whole score. The page-level and split-level values are Musibench's extension, computed the same way as for every other metric.


## Edge cases

| Case | CollabScore | Musibench |
| --- | --- | --- |
| No gold lyrics | `N/A` | no per-sample value. Invented lyrics on such a sample still add their operations to page and split values. |
| No gold extras, or no gold notes | division by zero (only lyrics are guarded) | no per-sample value, the same as for lyrics |
| Predicted file missing or unparseable | the score is skipped with a printed error (`compare_collection` catches the exception) | failure, and every gold object counts as one deleted object: 100 % in each category. Musibench does not compare with an empty score, as it does for OMR-NED: `musicdiff` reports a missing part as one `inspart`, which no category counts, so an empty prediction would get 0 %, the best value. |
| Gold file with no parts | the comparison runs, and the rates divide by zero | skipped (`gold not usable`), the same as for [OMR-NED](omr-ned.md) |


## In the report

- **Sample cards** show the `musicdiff` marks, the same as for [OMR-NED](omr-ned.md#in-the-report), of the comparison at the CollabScore detail level, and a line per category with its operations, e.g. "notes: noteins 3, notedel 2". Marked operations that no category counts (a missing measure, a wrong key signature) are listed on a line of their own, "not counted: insbar 1".
- **Operations by name**: for each category, how often each operation occurred over all evaluated samples, the same as the per-score detail pages of the CollabScore repository, and the operations not counted, so that a reader sees how much the rates leave out.


## `musicdiff` version

**Decision: Musibench computes the CollabScore edit rates with `musicdiff` 6.0**, the same version as [OMR-NED](omr-ned.md), and not with 5.1 or 5.2, which CollabScore's published results were made with.

This is a deliberate tradeoff, made to keep a single Python environment: one environment can hold only one `musicdiff` version, and running the CollabScore edit rates in a second environment with `musicdiff` 5.2 (and music21 9.9.1) would double the installation for one metric. The cost is that Musibench's numbers can differ slightly from numbers computed with CollabScore's own setup. On `C006_0`, 6.0 finds 38 operations instead of 39 (one `extradel` fewer); across `musicdiff` versions, OMR-NED moved by up to about a third of a percentage point on OmniOMR pages. Such differences are well below the variance between training runs of the same model, so they do not change conclusions drawn from the numbers. Compare Musibench's CollabScore numbers with numbers published by CollabScore with this in mind, and say which `musicdiff` version produced them (Musibench records it in [`binding.json`](../prediction-folder-structure.md#bindingjson)).

If exact agreement with CollabScore's published numbers is ever needed, the edit rates can be recomputed with `musicdiff` 5.2 and the same detail level, which reproduces `C006_0` exactly.


## Citing

TODO: add the BibTeX entry of the CollabScore paper (ICDAR 2026) once it is published.
