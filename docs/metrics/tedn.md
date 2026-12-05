# TEDn

**TEDn** (normalized Tree Edit Distance with note flattening) measures the cost of editing the predicted MusicXML tree into the gold MusicXML tree. It was proposed in [Further Steps towards a Standard Testbed for Optical Music Recognition](https://wp.nyu.edu/ismir2016/wp-content/uploads/sites/2294/2016/07/289_Paper.pdf) (ISMIR 2016), and was used again for the [OLiMPiC](https://github.com/ufal/olimpic-icdar24) dataset (ICDAR 2024). It is not widely used today. Musibench offers it to compare with results published with it.

| | |
| --- | --- |
| Metric name | `tedn` |
| Values | `TEDn` (lower is better, 0 % and more) |
| Kind | comparison |
| Gold files | `transcription.musicxml` |
| Predicted files | `transcription.musicxml` |
| Size of a sample | the *gold cost*: the cost of building the gold tree from an empty one |
| Reference implementation | [OLiMPiC](https://github.com/ufal/olimpic-icdar24) `app/evaluation/TEDn.py` and `TEDn_lmx_xml.py`, checked at commit `f4f45ac`; originally [`omreval`](https://github.com/ufal/omreval) `treedist_eval.py` |


## How it is computed

For one sample, as in `TEDn_lmx_xml` and `TEDn`:

1. **Prepare both trees.** The gold MusicXML is canonicalized (whitespace stripped). In both trees, `<duration>` values are converted to fractions of a quarter note (`actual_durations_to_fractional`), so that `<backup>` and `<forward>` are compared independently of the `<divisions>` chosen by the encoder. The comparison works on the single `<part>` of the score.
2. **Flatten notes.** Each `<note>` is encoded as a short string (`NoteContentCoder`): one character for the pitch (or `R` for a rest), the voice, the note type and the stem direction. Its `<notations>` stay as child elements. Without this, deleting a rest would cost as much as deleting six elements.
3. **Compute the tree edit distance** with the Zhang–Shasha algorithm (`zss`), with these costs (`Xml4ZSS_Levenshtein`):
   - insert a node: 1, or 1 + the length of its code for a note;
   - delete a node: 1;
   - change a node: 1 if the tag differs, plus, for notes, the Levenshtein distance between the two note codes, and for other elements 1 if their text differs.

   Some elements are ignored everywhere (sound, print and metadata elements, see `Xml4ZSS_Filtered`).
4. **Normalize** by the gold cost, the distance from a tree with only the root to the gold tree:

   ```
   TEDn = edit cost / gold cost
   ```

The normalizer depends only on the gold, so TEDn can exceed 100 % when the model predicts much extra content.

OLiMPiC lists thirteen corrections it made to the original `omreval` code at the top of `TEDn.py` (pitch encoding, stem `none`, durations of `<backup>`/`<forward>`, and others). Musibench uses the corrected OLiMPiC version.

OLiMPiC also has an `lmx` flavor, which removes directions, barlines and harmony from both trees, because LMX does not encode them. Musibench computes the `full` flavor, which suits any MusicXML-producing model.


## Aggregation

The state of a sample is *(edit cost, gold cost)*, stored in [`metrics/`](../prediction-folder-structure.md#samplesjsonl) as `{"edit_cost": 37, "gold_cost": 288}`. A page or a split sums both and divides once:

```
TEDn = Σ edit cost / Σ gold cost
```

This is exactly what OLiMPiC's `zeus/tedn_metric.py` does over a dataset.


## Differences from the reference

- **Predicted MusicXML instead of predicted LMX.** OLiMPiC's `TEDn_lmx_xml` takes an LMX prediction and delinearizes it to MusicXML. Musibench takes `transcription.musicxml` from the model and applies to it the same preparation as to the gold (fractional durations, single part). For a model that outputs LMX, delinearizing its output with `lmx` gives the same input as in OLiMPiC.
- **Failures.** A missing or unparseable prediction is evaluated as an empty `<part>`, as OLiMPiC does when delinearization crashes: 100 %.


## Limitations

- **Speed.** The tree edit distance grows about quadratically with the size of the tree. One system (about 4 measures) takes 30 to 120 seconds. TEDn is practical at the `Staves`, `Grandstaves` and `Systems` levels, not at the `Page` level.
- **One part only.** The reference implementation requires a score with exactly one part (a grandstaff is one part with two staves). Scores with more parts are refused, and Musibench reports them as skipped.


## Citing

```bibtex
@inproceedings{hajic2016testbed,
  title     = {Further Steps towards a Standard Testbed for Optical Music Recognition},
  author    = {Haji{\v{c}} jr., Jan and Novotn{\'y}, Ji{\v{r}}{\'\i} and Pecina, Pavel and Pokorn{\'y}, Jaroslav},
  booktitle = {Proceedings of the 17th International Society for Music Information Retrieval Conference},
  year      = {2016},
}

@inproceedings{mayer2024olimpic,
  title     = {Practical End-to-End Optical Music Recognition for Pianoform Music},
  author    = {Mayer, Ji{\v{r}}{\'\i} and Straka, Milan and Haji{\v{c}} jr., Jan and Pecina, Pavel},
  booktitle = {Document Analysis and Recognition -- ICDAR 2024},
  year      = {2024},
}
```
