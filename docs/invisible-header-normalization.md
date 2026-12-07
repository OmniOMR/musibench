# Invisible header normalization

Before comparing a predicted MusicXML file with a gold MusicXML file, Musibench rewrites the prediction's **invisible header** (the clef, key signature and time signature that apply to a staff but are not drawn on it) to the gold's. This is the only place where Musibench changes what a model produced. It is announced whenever it happens, recorded per sample, and the model's raw output is never modified. This page explains why it is needed, the exact rule, and where to see what it did.


## Why it is needed

In printed music, every system starts with a clef and a key signature, so a model that sees one staff sees its header. In manuscripts this is not so: a staff that continues the previous one often has no clef or key signature drawn at all. The clef is still there musically, and a pianist reads the staff with it, but nothing in the image says which one it is.

A model that transcribes one staff, or one system, cannot know such a clef. The convention of the [LMX](https://github.com/ufal/olimpic-icdar24) library, which [Zeus](https://github.com/OmniOMR/zeus) is trained with, is that the model writes an **invisible G2 clef** (G2 and F4 for a grandstaff), an invisible key of 0 and no time signature, and writes the notes by their position on the staff as if that were the clef. It is the job of whatever assembles the staves into a score (in Musibot, the glue pipeline) to replace this placeholder with the real clef from the context, transposing the notes so that they stay on the same staff lines. The LMX library provides that operation (`lmx.musicxml.omitted_staff_header`).

When Musibench evaluates staves, systems or pages, there is no assembling step, and the gold header is the context the model never had. MusicXML stores absolute pitches, so a staff read under an invisible G2 clef that is really an invisible F4 clef has every note wrong, even when the model placed each note on the right line. `musicdiff` does not count invisible objects themselves, but it does compare the pitches, so OMR-NED charges the whole staff. On the OmniOMR test staves, Zeus `ayce-2026-08-03` scores an OMR-NED of 45.07 % without the normalization and 39.70 % with it.

Only datasets of manuscripts have invisible headers: [OmniOMR](https://github.com/OmniOMR/omniomr) and [Dolores](https://github.com/CVC-DAG/dolores) so far, both in MusicXML. They were annotated before the LMX convention existed, and their annotators wrote the real invisible clef, which is what the annotation rule should be anyway: the gold should say what the music is, not what a model can guess. So the normalization has to happen in evaluation.


## The rule

The normalization applies to a sample when both its gold file and its predicted file are `transcription.musicxml`. It looks only at the **header** of each part: the `<clef>`, `<key>` and `<time>` elements at the start of its first measure. In a page or a system, later systems repeat no header in MusicXML, whether or not one is drawn on the paper, so the first measure is the only header there is.

Each element of the header is treated on its own: the clef of each staff, the key signature and the time signature. For each of them:

1. Read the element in the gold and in the prediction, and decide whether it is **invisible**:
   - an element with `print-object="no"` is invisible;
   - a missing clef is an invisible G2 clef, and in a part with several staves an invisible F4 clef on its second staff, as the LMX library fills them in (MuseScore has two ways of hiding a clef, and the annotators used both). So a grandstaff falls back to G2 and F4, while each of its staves on its own falls back to G2;
   - a missing key signature is an invisible key of 0, and a key of 0 counts as invisible even without `print-object="no"`, because it draws nothing either way;
   - a missing time signature is an invisible absence of one.
2. If the gold's element is invisible, **and** the prediction's element is invisible, and their values differ, the prediction's value is replaced by the gold's:
   - a **clef** is replaced, and the notes of its staff are transposed so that they stay on the same staff lines, with the same accidentals, up to the next visible clef;
   - a **key signature** is replaced, and the alterations of the notes are adjusted, up to the next key signature;
   - a **time signature** is replaced, removed or added, and nothing else changes.
3. In every other case the prediction is left as it is. A model that writes a visible clef where none is drawn, or an invisible one where the gold has a visible one, is evaluated on what it wrote.

The replacements are done by the functions of the LMX library that the training data of such models is made with (`normalize_invisible_header_clef`, `normalize_invisible_key_signature` and `normalize_invisible_time_signature`), so the evaluation undoes exactly what the training data did.

**Several parts and staves.** The parts of the gold and the prediction are paired in their order, and the clefs of a part by staff number. If the two files do not have the same number of parts, or a pair of parts does not have the same number of staves, the sample is not normalized.

**When the normalization refuses.** The LMX functions accept an invisible clef or key signature only in the header. Invisible key signatures later in the part that only repeat the current key are removed first, as the LMX functions do, but an invisible clef, key or time signature that changes something after the header makes them refuse. They also refuse some notation they do not support. Then the sample is not normalized: the metrics compare the prediction as it is, and the sample records why. The gold is never rewritten, only its header is read, so a gold file the LMX functions could not process is still evaluated normally. Where the gold has a key signature per staff, its value is used if all staves agree; otherwise the key signature is not normalized.

A sample that is normalized is otherwise evaluated like any other. On datasets of printed music the gold header is always visible, the rule never applies, and every metric gives the numbers of its reference implementation on the model's own output.


## What you see

**When evaluating**, the normalization is part of the plan, and the summary has a line for it, before *failures*:

```
Evaluating predictions/zeus-ayce-2026-08-03__UFAL.OmniOMR__Staves__2026-12-06-141527
  header-normalization (transcription.musicxml): 260 samples to check
  omr-ned (gold transcription.musicxml vs. predicted transcription.musicxml): 260 samples to compute

Evaluated zeus-ayce-2026-08-03 on UFAL.OmniOMR (test split, Staves level, 260 samples)

omr-ned               gold transcription.musicxml  vs. predicted transcription.musicxml
                      NED 34.89 %
header-normalization  transcription.musicxml 61 of 260 samples (clef 41, key 30, time 12)
failures              transcription.musicxml 2 (0.77 %)   transcription.lmx 0 (0.00 %)
time                  total 3 min   0.7 s per sample   (260 of 260 samples timed)

The invisible headers of 61 predicted MusicXML files were rewritten to the gold's before
comparing, see docs/invisible-header-normalization.md.
```

The line is printed whenever the normalization applies to the prediction, even when it changed no sample, so that a reader knows it was in place.

**In the prediction folder**, the normalization is a pseudo-metric, `header-normalization`, with one binding per predicted MusicXML file, computed whenever the prediction has a MusicXML output and the dataset has MusicXML gold. Its folder `metrics/header-normalization__transcription.musicxml/` has the usual `binding.json`, `samples.jsonl` and `aggregates.json` (see [Prediction folder structure](prediction-folder-structure.md#metrics)), and a `pages/` folder with the normalized predicted files, only for the samples whose prediction was changed. These are the files the MusicXML metrics compared, so you can open them next to the raw output in the prediction's `pages/`.

**In the report**, the [Header](report-structure.md#header) says how many samples were normalized, and the card of a normalized sample in [Samples to look at](report-structure.md#samples-to-look-at) says what was changed, e.g. *"invisible header rewritten to the gold's: clef G2 → F4, key 0 → +2"*. The card renders the normalized prediction, because that is what the edits refer to. It looks the same as the raw output would: the normalization keeps every note on its staff line with its accidentals, and the clef and key it changes are not drawn.


## Versions

The normalization has its own version, `1.0.0`, recorded in the `binding.json` of every binding that compares MusicXML with MusicXML (`header_normalization_version`). A binding whose normalization version differs from the installed one is stale and recomputed, like one whose metric version changed. The LMX library (`linearized-musicxml`) is pinned exactly, and raising it bumps the version of the normalization along with those of the metrics that use LMX.


## Limits

- **MusicXML only.** The LMX functions work on MusicXML, and the datasets with invisible headers are in MusicXML only. A prediction in MEI or \*\*kern compared with MusicXML gold is not normalized. An LMX prediction is not normalized either: [SER for LMX](metrics/ser.md#ser-lmx) brings the gold's invisible header to the LMX placeholder instead, as Zeus prepares its data, because LMX cannot say that a clef is invisible.
- **The gold must say what is drawn.** The rule trusts the gold's `print-object`. A gold file that marks a clef as visible where none is drawn makes the rule skip a staff it should normalize. That is a bug in the dataset, to be fixed there. Known cases: the page-level gold of Dolores marks every header clef as visible, so Dolores pages are not normalized, while its staves, grandstaves and systems are.
- **Only the header.** A clef or key change in the middle of a part is never normalized: it is drawn, and the model has to read it.
