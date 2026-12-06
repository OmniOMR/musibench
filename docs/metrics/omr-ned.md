# OMR-NED

**OMR Normalized Edit Distance** measures how much of a transcribed score must be edited to turn it into the gold score. It was introduced with the [Sheet Music Benchmark](https://arxiv.org/pdf/2506.10488) (ISMIR 2025). It is computed by [`musicdiff`](https://github.com/gregchapman-dev/musicdiff), and it is becoming the standard metric for comparing end-to-end OMR systems. It compares the music itself, not a particular file format, so a model that writes MusicXML can be compared with one that writes MEI or \*\*kern.

Musibench computes OMR-NED by calling `musicdiff` itself, the same functions that its own `diff_ml_training` batch evaluation uses. The results are therefore the numbers `musicdiff` reports.

| | |
| --- | --- |
| Metric name | `omr-ned` |
| Values | `NED` (lower is better, 0–100 %) |
| Kind | comparison |
| Gold files | `transcription.musicxml`, `transcription.mei`, `transcription.krn` |
| Predicted files | `transcription.musicxml`, `transcription.mei`, `transcription.krn`, in any combination with the gold |
| Size of a sample | notation size of the gold score plus that of the predicted score |
| Reference implementation | [`musicdiff`](https://github.com/gregchapman-dev/musicdiff) 6.0 (PyPI, September 2026; tag `v6.0.0`, commit `0368856`) |


## How it is computed

For one sample:

1. **Parse both files with music21** (with [converter21](https://github.com/gregchapman-dev/converter21) for MEI and \*\*kern). The predicted file is parsed with `acceptSyntaxErrors=True`, so a \*\*kern file with small syntax errors is repaired rather than refused. A predicted file that cannot be parsed at all becomes an empty score.
2. **Annotate both scores** (`AnnScore(score, detail)`) at `musicdiff`'s default detail level, `DetailLevel.AllObjects`. This compares notes and rests with everything attached to them (pitches, note heads, dots, beams and flags, tuplets, ties, articulations, ornaments, grace notes) and all other objects (clefs, key and time signatures, directions, barlines, staff details, chord symbols, ottavas, arpeggios, lyrics). It does not compare style (stem directions, colors, fonts), metadata (title, composer) or voicing (which voice or chord a note belongs to). These are the same defaults as the `musicdiff` command line.
3. **Compute the edit distance** (`Comparison.annotated_scores_diff(predicted, gold)`). It is the minimal cost of the operations that turn the predicted score into the gold score: inserting, deleting and editing measures, notes, extras and lyrics. Each operation costs as many symbols as it changes (see below).
4. **Normalize** (`Visualization.get_omr_ned`):

   ```
   NED = edit distance / (notation size of gold + notation size of prediction)
   ```

The **notation size** (`notation_size()` of the annotated objects) counts the symbols a reader sees:

- a note or rest: its pitches, the note head, each dot, each beam or flag, each tuplet, each articulation and expression, and the grace-note markings;
- an extra object (clef, signature, direction, …): the length of its text content, plus one for its symbol, one for its duration, and one per item of additional information;
- a lyric: the length of the syllable, plus one for its position and one for its verse identifier.

Because the predicted score is part of the normalizer, OMR-NED is never above 100 %. Deleting everything that was predicted and inserting everything in the gold costs exactly the two sizes together. An empty prediction scores exactly 100 %.


## Aggregation

The state of a sample is *(edit distance, gold notation size, predicted notation size)*, stored in [`metrics/`](../prediction-folder-structure.md#samplesjsonl) as `{"edit_distance": 102, "gold_size": 90, "predicted_size": 52}`. A page or a split sums the three numbers and divides once:

```
NED = Σ edit distance / (Σ gold size + Σ predicted size)
```

This is exactly what `musicdiff.diff_ml_training` reports as the overall score of a batch. It is a micro-average: a long page weighs more than a short one.


## Edge cases

| Case | `musicdiff` | Musibench |
| --- | --- | --- |
| Predicted file missing | — (not handled) | failure, evaluated as an empty score: 100 % |
| Predicted file cannot be parsed | becomes an empty score: 100 % | the same, and also counted as a failure |
| Both scores empty | `NED` = 0.0 | no per-sample value; adds 0 to all sums, so aggregates are the same |
| Gold has no parts | sample skipped (`None`) | sample skipped, with the reason *gold not usable* |
| MusicXML gold and prediction with invisible headers | compares absolute pitches: a wrong invisible clef makes every note wrong | the prediction's invisible header is first rewritten to the gold's, see [Invisible header normalization](../invisible-header-normalization.md) |

These are the only places where Musibench adds anything to `musicdiff`. The last one happens before `musicdiff` is called, and never on printed music, where the gold header is always visible; `musicdiff` then compares the normalized prediction as it would any other. A missing file has to be handled before `musicdiff` is called, and a value of 0/0 is shown as "no value" in reports, like for every other metric (see [Report structure](../report-structure.md#values-with-nothing-to-measure)).


## Versions, dependencies and speed

**The `musicdiff` version changes the values.** On 87 OmniOMR test samples (61 staves and 6 pages with realistic errors, and 10 pairs of unrelated staves), `musicdiff` 5.1 and 6.0 gave different OMR-NED on 18 samples, all of them with lyrics: for example 8.55 % and 8.88 % for the same page. Version 6.0 changed how lyrics are compared and sized. Numbers are therefore comparable only when computed with the same `musicdiff` version. Musibench records it in the metric's implementation version and in `binding.json` (see [`metrics/`](../prediction-folder-structure.md#bindingjson)). The Sheet Music Benchmark was published in 2025, before 6.0.

**Dependencies.** `musicdiff` 6.0 is pure Python and installs from PyPI with its dependencies: `music21>=10.5.0`, `converter21>=4.0.2` and `numpy` (music21 also brings `matplotlib`, `joblib`, `jsonpickle`, `requests` and a few small packages; about 320 MB installed). It requires **Python 3.12** or newer, so Musibench does too. No program has to be installed on the system (MuseScore is needed only to render the sample cards of the report).

**Speed**, measured on one core of a laptop (Intel Core i7-1355U), parsing, annotation and diff together:

| Samples | `musicdiff` 6.0 | of which the diff | `musicdiff` 5.1 |
| --- | --- | --- | --- |
| OmniOMR staff | 15 ms on average, at most 42 ms | under 2 ms | 17 ms on average |
| OmniOMR page | 0.24 s on average, at most 0.44 s | under 11 ms | 0.32 s on average, diff up to 0.49 s |
| CollabScore `C452_0`, whole score, 19,500 gold symbols | 6.9 s | 0.8 s | 53 s, of which the diff 51.5 s |
| CollabScore `C456_0`, whole score, 48,100 gold symbols | 30 s | 4.1 s | more than 10 minutes |

With 6.0, most of the time goes to parsing and annotating the scores. The diff itself, which grows quickly with the difference between the scores in 5.x, takes a fraction of it. An OmniOMR split of 20 pages or 260 staves is evaluated in a few seconds.


## In the report

- **Sample cards** show the gold and the predicted score with the differences marked by `musicdiff` itself (`Visualization.mark_diffs` colors the edited objects red). The marked scores are rendered with MuseScore, without the text labels `mark_diffs` adds, and a line below them names the edits by kind.
- **Edits by kind**: the edit distance of the whole split, broken down by `musicdiff`'s own categories (`Visualization.get_edit_distances_dict`: *wrong pitch OMR-ED*, *wrong lyric OMR-ED*, …). It shows which kind of error costs the model the most.


## Citing

```bibtex
@inproceedings{martinez-sevilla2025smb,
  title     = {Sheet Music Benchmark: Standardized Optical Music Recognition Evaluation},
  author    = {Juan C. Martinez-Sevilla and Joan Cerveto-Serrano and Noelia Luna-Barahona and
               Greg Chapman and Craig Sapp and David Rizo and Jorge Calvo-Zaragoza},
  booktitle = {Proceedings of the 26th International Society for Music Information Retrieval Conference},
  pages     = {618--625},
  year      = {2025},
  doi       = {10.5281/zenodo.17811446},
}

@inproceedings{foscarin2019diff,
  title     = {A diff procedure for music score files},
  author    = {Foscarin, Francesco and Jacquemard, Florent and Fournier-S'niehotta, Raphael},
  booktitle = {6th International Conference on Digital Libraries for Musicology},
  pages     = {58--64},
  year      = {2019},
}
```


## Open questions

- Confirm with the Sheet Music Benchmark authors that their published numbers use the default detail level (`AllObjects`). `musicdiff` also offers `NoteStaffPosition`, which compares staff positions instead of pitches so that a wrong clef does not make every following note wrong.
