# Symbol Error Rate (SER)

**Symbol Error Rate** is the edit distance between the predicted and the gold token sequence, divided by the length of the gold sequence. It is the standard metric for developing image-to-sequence OMR models. It is cheap, it is computed on exactly what the model outputs, and every error is a concrete token that can be listed.

SER is only as meaningful as the tokenization it counts. Two models with different tokenizations cannot be compared by SER. That is why Musibench treats it as an *introspection* metric, and why there is a separate metric for each tokenization. Each one follows the implementation of the lab that introduced the tokenization:

| Metric name | Tokenization | Values | Gold file | Predicted file | Reference implementation |
| --- | --- | --- | --- | --- | --- |
| `ser-lmx` | [Linearized MusicXML](https://github.com/OMR-Research/lmx) | `SER`, `SER-nt` | `transcription.musicxml` | `transcription.lmx` | [OLiMPiC](https://github.com/ufal/olimpic-icdar24) `zeus/ser_metric.py` (commit `f4f45ac`), [Zeus](https://github.com/OmniOMR/zeus) `evaluation/symbol_error_rate.py` and, for the gold, `musicorpus/convert_musicxml.py` (commit `02f2579`) |
| `ser-kern` | \*\*kern tokens, as scored by the [Sheet Music Transformer](https://github.com/antoniorv6/SMT) | `SER` | `transcription.krn` | `transcription.krn` | [SMT](https://github.com/antoniorv6/SMT) `eval_functions.py` (commit `20d8240`) |

Both: lower is better, 0 % and more, kind *introspection*. The size of a sample is the number of gold tokens.


## How it is computed

For each sample, the gold and the predicted files are turned into token sequences (see below). Then:

```
edits  = Levenshtein distance between the two token sequences (insertion, deletion, substitution, each costs 1)
SER    = edits / number of gold tokens
```

Insertions count as errors but add nothing to the number of gold tokens. So a model that predicts far too much can score above 100 %.


## Aggregation

The state of a sample is *(edits, gold tokens)*, stored in [`metrics/`](../prediction-folder-structure.md#samplesjsonl) as `{"edits": 9, "gold_tokens": 141}`. `ser-lmx` stores the same pair for `SER-nt` under `"no_tuplets"`. A page or a split sums both and divides once:

```
SER = Σ edits / Σ gold tokens
```

This is what all the reference implementations do: OLiMPiC's `ser_metric`, Zeus's `symbol_error_rate`, and SMT's `compute_metric` all accumulate the edits and the lengths over the dataset and divide at the end.


## `ser-lmx`

**Tokens**: the LMX string split on whitespace.

**Gold**: `transcription.musicxml` is linearized to LMX inside the metric with the `lmx` package, the way Zeus turns a MusiCorpus sample into its training and test data (`convert_musicxml`):

1. The file must have exactly one part, a staff or a grandstaff (two staves).
2. Its **invisible header is normalized to the LMX placeholder**: an invisible clef becomes an invisible G2 clef (G2 and F4 for a grandstaff), an invisible key signature becomes an invisible key of 0, and an invisible time signature is removed, with the notes kept on their staff lines. Visible ones are kept. This is done by the functions of the LMX library that the [invisible header normalization](../invisible-header-normalization.md) uses (`normalize_invisible_header_clef`, `normalize_invisible_key_signature`, `normalize_invisible_time_signature`, with `when_*_visible="dont-normalize"`).
3. The part is encoded by the LMX `Encoder`, and its tokens are the gold sequence.

Step 2 is what makes the gold comparable with what a staff-level model can see: it cannot know an invisible clef, and writes the placeholder, so a manuscript staff with an invisible F4 clef would otherwise count every note as wrong. It changes nothing on printed music, which has no invisible headers. On OmniOMR test staves, Zeus's SER is 26.9 % with this step and 29.5 % without it. It is the same idea as the invisible header normalization of MusicXML predictions, applied from the other side: LMX has no clef that is both invisible and known, so the gold is brought to the placeholder rather than the prediction to the gold.

A gold file that this conversion fails on (several parts, or an invisible clef or key signature after the header, which the LMX functions refuse) is skipped as `gold not usable`, as Zeus leaves such a sample out of its dataset. So `ser-lmx` has values on staff, grandstaff and system levels, but not on pages with several parts.

The LMX version is part of the metric's implementation version. It must be the version the model was trained with, otherwise the values are meaningless (see [Rough edges](../rough-edges.md)).

**Prediction**: `transcription.lmx`, as produced by the model, split on whitespace after removing the final line break. A file that is not UTF-8 cannot be parsed.

**Values**:

- `SER` over all tokens.
- `SER-nt` (`SERnotuplets` in OLiMPiC and Zeus) leaves out the tuplet tokens on both sides before computing the distance: `tuplet:start`, `tuplet:stop` and tuplet ratios matching `^\d+in\d+$` (e.g. `3in2`). The OLiMPiC paper reports it because tuplets are often written inconsistently in the gold data.

The Levenshtein distance is computed with the `Levenshtein` package, as in OLiMPiC and Zeus. Their pure-Python fallback computes the same numbers.


## `ser-kern`

SMT models predict *bekern* tokens: \*\*kern split into smaller pieces at `·` and `@`. SMT does not compute SER on these pieces. Its trainer (`smt_trainer.py`) joins the predicted pieces back into \*\*kern text before scoring. The unit of SER is therefore **one \*\*kern token**, not one bekern piece. That is why the Musibench metric is called `ser-kern`: it scores \*\*kern files, whichever tokenization the model used internally.

Musibench applies to both files what SMT applies to its gold before scoring, with SMT's own code (`metrics/vendor/smt/`, copied unchanged from `utils.py` and `eval_functions.py`):

1. **Cleaning** (`clean_kern`): lines containing any of the interpretations `*staff1`, `*staff2`, `*ped`, `*Xped`, `*tremolo`, `*Xtremolo`, `*tuplet`, `*Xtuplet`, `*cue`, `*Xcue`, `*rscale:1/2`, `*rscale:1`, `*kcancel` or `*below` are removed, then lines of null interpretations only (`*` in every spine), then surrounding whitespace.
2. **Splitting** (`parse_kern`, in the `kern` format): barline numbers are removed (`=12` becomes `=`), stem directions written as bekern pieces (`·/`, `·\`) are removed, and the bekern and ekern separators `·` and `@` are removed, so a file written in bekern form is scored the same as plain \*\*kern. Spaces, tabs and line breaks become the pieces `<s>`, `<t>` and `<b>`. `parse_kern` also means to remove stem directions after a space (` /`, ` \`), but it does so after spaces have become `<s>`, so only the slash goes, and the space stays: `4d /` is scored as `4d` followed by an empty token. Musibench keeps this, as it keeps the rest of SMT's code.
3. **The spine header is removed**: the first line, if it holds the exclusive interpretations (`**kern`, `**ekern`, `**bekern`). SMT removes the first four pieces instead, which is that line for a score of two spines (see [Open questions](#open-questions)).
4. **Decoding**, as `smt_trainer.py` decodes its gold for scoring: the pieces are joined back, `<t>` becomes a tab, `<b>` a line break and `<s>` a space.

**Tokens**, as in `parse_krn_content` of SMT's `eval_functions.py`: every line break of the decoded text becomes the token `<b>`, every tab `<t>`, and the text is split on single spaces. So the tokens are the cells of the \*\*kern spines (a chord gives one token per note, because chord notes are separated by spaces), plus `<b>` and `<t>`.

**Values**: `SER`. SMT also reports a character error rate (CER) and a line error rate (LER) from the same strings. Musibench does not compute them for now.


## Edge cases

| Case | Reference implementations | Musibench |
| --- | --- | --- |
| Predicted file missing or unparseable (not UTF-8) | not handled (all predictions are strings) | failure, evaluated as an empty sequence: every gold token is a deletion, 100 % |
| Gold sequence empty | OLiMPiC and Zeus refuse a dataset with no gold tokens at all | no per-sample value; the sample's insertions still count in page and split values |
| `ser-lmx`: gold that cannot be converted to LMX (several parts, a header the LMX functions refuse) | Zeus leaves the sample out of its dataset | skipped, `gold not usable` |
| `ser-kern`: gold file not UTF-8 | — | skipped, `gold not usable` |


## In the report

- **Sample cards** show the gold and predicted token sequences aligned one above the other, with substitutions, deletions and insertions highlighted, and a line with their counts. The alignment is one of the cheapest ones; where several are equally cheap, which one is shown is arbitrary, but the number of edits is always the distance.
- **Tokens most often involved in edits**: the 30 tokens with the most edits over all evaluated samples, each with how often it was substituted (counted on the gold token), deleted or inserted, relative to its count in the gold.


## Citing

```bibtex
@inproceedings{mayer2024olimpic,
  title     = {Practical End-to-End Optical Music Recognition for Pianoform Music},
  author    = {Mayer, Ji{\v{r}}{\'\i} and Straka, Milan and Haji{\v{c}} jr., Jan and Pecina, Pavel},
  booktitle = {Document Analysis and Recognition -- ICDAR 2024},
  year      = {2024},
}

@inproceedings{riosvila2024smt,
  title     = {Sheet Music Transformer: End-To-End Optical Music Recognition Beyond Monophonic Transcription},
  author    = {R{\'\i}os-Vila, Antonio and Calvo-Zaragoza, Jorge and Paquet, Thierry},
  booktitle = {Document Analysis and Recognition -- ICDAR 2024},
  year      = {2024},
  doi       = {10.1007/978-3-031-70552-6_2},
}
```


## Open questions

- Confirm with the SMT authors that the normalization above is what their published SER numbers used. In particular, `parse_kern` drops the first four tokens, which is the header of a two-spine (pianoform) score, not of every score.
