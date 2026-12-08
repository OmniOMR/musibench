# Evaluating a prediction

This guide shows how to compute metrics for a *Prediction* and read the report. It assumes you already have a prediction in your `predictions` folder, made with a [local model](performing-prediction-with-local-models.md), with [Musibot](performing-prediction-with-musibot.md), or [by yourself](performing-prediction-with-local-models.md#predictions-produced-without-musibench).


## Evaluate

```bash
musibench evaluate predictions/zeus-ayce-2026-08-03__UFAL.OmniOMR__Staves__2026-12-04-135851
```

That's all. Musibench looks at which files the model produced (the outputs listed in the prediction's `prediction.json`), picks all metrics that can evaluate them against the gold data of the dataset (except [TEDn](#metrics-computed-only-on-request), which you have to ask for), computes them and prints the results:

```
Evaluated zeus-ayce-2026-08-03 on UFAL.OmniOMR (test split, Staves level, 260 samples)

omr-ned                gold transcription.musicxml  vs. predicted transcription.musicxml
                       NED 14.21 %
collabscore-edit-rate  gold transcription.musicxml  vs. predicted transcription.musicxml
                       notes 9.07 %   context 20.13 %   lyrics 34.96 %
ser-lmx                gold transcription.musicxml  vs. predicted transcription.lmx   (introspection)
                       SER 6.38 %   SER-nt 6.21 %
header-normalization   transcription.musicxml 61 of 260 samples (clef 41, key 30, time 12)
failures               transcription.musicxml 3 (1.15 %)   transcription.lmx 0 (0.00 %)
time                   total 31 min   7.2 s per sample   (260 of 260 samples timed)

Report: predictions/zeus-ayce-2026-08-03__UFAL.OmniOMR__Staves__2026-12-04-135851/reports/report.html
        predictions/zeus-ayce-2026-08-03__UFAL.OmniOMR__Staves__2026-12-04-135851/reports/report.pdf
```

These are the dataset-level numbers, **micro-averaged**: for SER, all edits in all samples divided by all gold tokens in all samples, not an average of per-sample percentages. So a long staff weighs more than a short one. Samples the model failed on count as a 100% error (see [Metrics API](metrics-api.md#failures)).

**Predicted MusicXML may be adjusted before comparing.** Where a staff has no clef or key signature drawn, the gold says which one applies (as an invisible one), but a model that sees only that staff cannot know it. If the gold and the prediction both have an invisible clef, key or time signature at the start of a part, the prediction's is replaced by the gold's, keeping its notes on the same staff lines. The `header-normalization` line says how many samples this changed, and the summary ends with a reminder. It matters for manuscripts (OmniOMR, Dolores), and never applies to printed music. The model's raw output is not modified. See [Invisible header normalization](invisible-header-normalization.md) for the exact rule.

*Introspection* metrics, such as SER on LMX tokens, are meant for developing your own model, not for comparing it with others (another model may use a different tokenization). They are computed and reported, but marked as such.

Each metric has a page that explains exactly what it counts and which reference implementation it follows: [OMR-NED](metrics/omr-ned.md), [CollabScore edit rates](metrics/collabscore.md), [SER](metrics/ser.md), [TEDn](metrics/tedn.md).


## Read the report

Open `reports/report.html` in the prediction folder in your browser. It goes from the most aggregated to the most detailed:

1. **Summary** — the numbers above, plus how many samples failed and how many had no gold data for a metric.
2. **Distributions** — for each metric, a chart of the per-sample values, with the median and the extremes. The dataset-level number is micro-averaged, while these are per sample, so the median can differ noticeably from it.
3. **Scores** — every score with its values, worst first. Pages are grouped into scores by the `title_description` and `author` of their `metadata.json`; the section is left out when the dataset does not tell scores apart.
4. **Pages** — every page with its values, worst first. For a staff-level prediction, a page's value is aggregated over its staves (micro-averaged again), and a second table lists all the staves.
5. **Samples to look at** — the best, the median and the worst samples, each with its image, the gold and the predicted transcription rendered side by side, and what the metric found wrong (e.g. which notes were edited).
6. **Metric-specific analyses** — e.g. for SER, which tokens are most often involved in edits.
7. **Failures** — the samples with a missing or unparseable output, with the error the model reported (from `execution.json`).

Every sample in the report links to its folder in the prediction's `pages/`, so when something looks odd, you can open the predicted files themselves.

The report is a single HTML file with everything embedded, so you can send it to someone as it is. If Chromium is installed, Musibench also prints it to `reports/report.pdf`. The scores in the sample cards are rendered with MuseScore, if it is installed (see [Setting up Musibench](setting-up-musibench-on-your-machine.md#rendering-scores-and-printing-the-pdf)). [Report structure](report-structure.md) describes every section in detail.

The values of every sample are also stored in the prediction's `metrics/` folder, in a form meant to be read by programs, if you want to do your own analysis (see [Prediction folder structure](prediction-folder-structure.md#metrics)). For example, with pandas:

```python
import pandas as pd

binding = "predictions/zeus-ayce-2026-08-03__UFAL.OmniOMR__Staves__2026-12-04-135851/metrics/omr-ned__transcription.musicxml__transcription.musicxml"
samples = pd.read_json(f"{binding}/samples.jsonl", lines=True)
samples["NED"] = samples["values"].str["NED"]
print(
    samples.sort_values("NED", ascending=False).head(10)[["page", "subdivision", "status", "NED"]]
)
```


## Choose the metrics yourself

To see which metrics there are:

```bash
musibench metrics
```

```
METRIC                 KIND           DEFAULT  GOLD FILES                          PREDICTED FILES
omr-ned                comparison     yes      transcription.{musicxml,mei,krn}    transcription.{musicxml,mei,krn}
collabscore-edit-rate  comparison     yes      transcription.{musicxml,mei,krn}    transcription.{musicxml,mei,krn}
ser-lmx                introspection  yes      transcription.musicxml              transcription.lmx
ser-kern               introspection  yes      transcription.krn                   transcription.krn
tedn                   comparison     no       transcription.musicxml              transcription.musicxml
```

Then name them with `--metric` (repeatable). Only these are computed, in addition to *failures* and *time*, which are always computed:

```bash
musibench evaluate predictions/... --metric omr-ned
```

A metric compares one gold file with one predicted file. Usually there is an obvious choice (the same file on both sides), and Musibench takes it. When there is not, give the files after colons, as `metric:gold-file:predicted-file`. For example, to compare predicted MusicXML with gold MEI:

```bash
musibench evaluate predictions/... --metric omr-ned:transcription.mei:transcription.musicxml
```

The same metric can be used several times with different files. Each combination is reported separately.


### Metrics computed only on request

[TEDn](metrics/tedn.md) needs minutes and gigabytes of memory on large systems, and skips every sample whose gold is too large for it, so it is not computed by default. `musibench metrics` marks such metrics with `no` in its `DEFAULT` column. Ask for it with `--metric`:

```bash
musibench evaluate predictions/... --metric tedn
```

Because evaluation is [incremental](#evaluating-again), this adds TEDn to the metrics already computed, and the report shows all of them.


## Evaluating again

Evaluation is incremental. Running `musibench evaluate` again computes only what is missing:

- metrics you have not computed for this prediction yet (so you can add a metric later without waiting for the others again),
- metrics whose implementation changed since (a new Musibench version may fix a metric; old values are never silently mixed with new ones), including a change of the [invisible header normalization](invisible-header-normalization.md#versions) for the metrics comparing MusicXML,
- samples whose predicted or gold files changed since (e.g. you resumed an interrupted prediction, or updated the dataset to a minor version with fixed annotations). Musibench keeps a fingerprint of both files of every sample, so it recomputes only those samples.

An evaluation that was interrupted continues from the samples already computed.

The report is then rebuilt from all metrics computed so far. Use `--recompute` to compute everything from scratch anyway.


## Options

| Option | Meaning |
| --- | --- |
| `--metric` | Metric to compute, as `metric`, `metric:gold-file` or `metric:gold-file:predicted-file`. Repeatable. Default: all metrics that apply, except those computed only on request (TEDn). |
| `--recompute` | Compute everything again, even what is already up to date. |
| `--jobs` | How many samples are evaluated in parallel. Default: the number of CPU cores. Most metrics take well under a second per page (OMR-NED: about 0.25 s), but TEDn (when asked for) takes up to minutes per system and whole-score samples can take tens of seconds, so this matters on large datasets. |


## When something goes wrong

**The dataset version does not match** — the prediction records the version of the dataset it was made on. If your `datasets` folder now holds a different major version, the samples may differ and Musibench refuses to evaluate. Use the dataset version the prediction was made with, or predict again. A different minor version (fixed annotations) only produces a warning.

**Many samples were skipped for missing gold data** — not every dataset has every file. A dataset that has MusicXML for staves may lack MEI, or have layout only for some pages. Check which files the dataset provides in its `README.md`, and choose a different gold file with `metric:gold-file`.

**A metric says the prediction cannot be parsed** — that sample counts as a failure. Open the predicted file in `pages/` (the report links to it); often it is a model output that is valid text but invalid notation.


To compare your model with another one, evaluate both on the same dataset, split and level, and open their reports side by side. Their numbers are comparable when both used the same metrics with the same metric versions (listed in the [Metrics](report-structure.md#metrics) table of each report).
