# Symbol Error Rate (SER)

**Symbol Error Rate** is the edit distance between the predicted and the gold token sequence, divided by the length of the gold sequence. It is the standard metric for developing image-to-sequence OMR models. It is cheap, it is computed on exactly what the model outputs, and every error is a concrete token that can be listed.

SER is only as meaningful as the tokenization it counts. Two models with different tokenizations cannot be compared by SER. That is why Musibench treats it as an *introspection* metric, and why there is a separate metric for each tokenization. Each one follows the implementation of the lab that introduced the tokenization:

| Metric name | Tokenization | Values | Gold file | Predicted file | Reference implementation |
| --- | --- | --- | --- | --- | --- |
| `ser-lmx` | [Linearized MusicXML](https://github.com/OMR-Research/lmx) | `SER`, `SER-nt` | `transcription.musicxml` | `transcription.lmx` | [OLiMPiC](https://github.com/ufal/olimpic-icdar24) `zeus/ser_metric.py` (commit `f4f45ac`), [Zeus](https://github.com/OmniOMR/zeus) `evaluation/symbol_error_rate.py` (commit `02f2579`) |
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

**Gold**: `transcription.musicxml` is linearized to LMX inside the metric with the `lmx` package. The LMX version is part of the metric's implementation version. It must be the version the model was trained with, otherwise the values are meaningless (see [Rough edges](../rough-edges.md)).

**Prediction**: `transcription.lmx`, as produced by the model.

**Values**:

- `SER` over all tokens.
- `SER-nt` (`SERnotuplets` in OLiMPiC and Zeus) leaves out the tuplet tokens on both sides before computing the distance: `tuplet:start`, `tuplet:stop` and tuplet ratios matching `^\d+in\d+$` (e.g. `3in2`). The OLiMPiC paper reports it because tuplets are often written inconsistently in the gold data.

The Levenshtein distance is computed with the `Levenshtein` package, as in OLiMPiC and Zeus. Their pure-Python fallback computes the same numbers.


## `ser-kern`

SMT models predict *bekern* tokens: \*\*kern split into smaller pieces at `·` and `@`. SMT does not compute SER on these pieces. Its trainer (`smt_trainer.py`) joins the predicted pieces back into \*\*kern text before scoring. The unit of SER is therefore **one \*\*kern token**, not one bekern piece. That is why the Musibench metric is called `ser-kern`: it scores \*\*kern files, whichever tokenization the model used internally.

**Tokens**, as in `parse_krn_content` of SMT's `eval_functions.py`:

1. Every line break is replaced by the token `<b>`, every tab by `<t>`.
2. The text is split on single spaces. So the tokens are the cells of the \*\*kern spines (a chord gives one token per note, because chord notes are separated by spaces), plus `<b>` and `<t>`.

**Normalization** applied to both files before tokenizing, as SMT applies it to its data (`parse_kern` in `utils.py` and the decoding in `smt_trainer.py`):

- The bekern and ekern separators `·` and `@` are removed, so a file written in bekern form is scored the same as plain \*\*kern.
- Stem directions written as separate pieces (`·/`, `·\`) are removed.
- The spine header (`**kern` / `**ekern` / `**bekern` line) is removed.
- A final line break is removed, so that the file does not end with an empty token.

**Values**: `SER`. SMT also reports a character error rate (CER) and a line error rate (LER) from the same strings. Musibench does not compute them for now.


## Edge cases

| Case | Reference implementations | Musibench |
| --- | --- | --- |
| Predicted file missing or unparseable | not handled (all predictions are strings) | failure, evaluated as an empty sequence: every gold token is a deletion, 100 % |
| Gold sequence empty | OLiMPiC and Zeus refuse a dataset with no gold tokens at all | no per-sample value; the sample's insertions still count in page and split values |


## In the report

- **Sample cards** show the gold and predicted token sequences aligned one above the other, with substitutions, deletions and insertions highlighted.
- **Tokens most often involved in edits**: for each token, how often it was substituted, deleted or inserted, relative to its count in the gold.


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
