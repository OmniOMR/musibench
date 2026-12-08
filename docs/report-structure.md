# Report structure

This file describes the structure of a *Report* of an *Evaluation* (see [Domain model](domain-model.md)): the `reports/report.html` file in a prediction folder, and its PDF print `reports/report.pdf`. [Evaluating a prediction](evaluating-a-prediction.md#read-the-report) describes the report for the user. This page defines what it contains and how its content is computed.

A report is built only from the prediction's `prediction.json`, its `metrics/` folder and its `execution.json` files, plus the gold and predicted files for the previews. It computes no metric values itself. It is rebuilt after every `musibench evaluate`, so it always shows all *MetricBindings* computed so far.

The sections go from the most aggregated to the most detailed:

1. [Header](#header)
2. [Warnings](#warnings) (only if there are any)
3. [Metrics](#metrics)
4. [Summary](#summary)
5. [Distributions](#distributions)
6. [Scores](#scores) (only if the split has more than one score)
7. [Pages](#pages)
8. [Samples](#samples) (only if the level is not `Page`)
9. [Samples to look at](#samples-to-look-at)
10. [Metric-specific analyses](#metric-specific-analyses)
11. [Failures](#failures)
12. [Time](#time)

How the file is built (self-contained HTML, printed to PDF) is described in [File format](#file-format) at the end.

The examples below all come from one report: the model `zeus-ayce-2026-08-03` on the `test` split of `UFAL.OmniOMR` (20 pages) at the `Staves` level (260 samples), evaluated by default and once more with `--metric tedn`. The numbers match the example in [Evaluating a prediction](evaluating-a-prediction.md#evaluate). To keep the tables narrow, the examples leave out the `SER-nt` value of `ser-lmx`; a real report has a column for it.


## Conventions

These rules apply to the whole report.

**Primary value** — The first value of the first *comparison* binding, in the order of the [Metrics](#metrics) table. In the example, it is `NED` (the total of OMR-NED). If the evaluation has only introspection bindings, the first value of the first binding is used. The report sorts tables and picks samples to look at by the primary value. The pseudo-metrics *failures* and *time* are never primary.

**Order of bindings** — The bindings are in the order they were given with `--metric` in the evaluation that built the report. Without `--metric`, and for the bindings computed by earlier evaluations, they follow the order of `musibench metrics`. *failures* and *time* always come last.

**Worst first** — Tables are sorted from the worst to the best primary value. "Worst" depends on the direction of the metric: the highest value for error rates (NED, SER), the lowest for scores (mAP). When the values are equal, the larger sample comes first (see *Size* below), and then the sample ID, so the order is stable between runs.

**Number format** — Values that are fractions are shown as percentages with two decimals (`14.21`), as is usual in papers, so that numbers can be copied from the report into a paper as they are. The `%` sign is left out in table cells. Values that are not fractions are shown in their own units (`7.2 s`).

**Special cells** — A sample whose predicted file is missing or cannot be parsed shows `FAIL` in the columns of the affected bindings. It is evaluated as an empty prediction, which is a 100% error wherever the sample has something to measure (see [Metrics API](metrics-api.md#failures)). A cell shows `—` when a sample has no value: either the gold file of the binding is missing (the sample is left out of the binding's aggregates), or there is nothing to measure in the sample (see [Values with nothing to measure](#values-with-nothing-to-measure)). `FAIL` takes precedence over `—`.

**Page names** — Page names can be long (the OmniOMR ones are 73 characters), so a name longer than 25 characters is shortened to its first and last 12 characters: `1d507bc2-87e…1f616d09edf6`. The full name is shown only in the [Pages](#pages) table, and every shortened name links to its row there.

**Links** — Links are the only interactive element of the report (see [File format](#file-format)). There are two kinds:

- *Within the report*: a shortened page name links to the page's row in [Pages](#pages), and a sample in [Samples to look at](#samples-to-look-at) or [Failures](#failures) links to its row in [Samples](#samples). These work in the PDF too.
- *To the prediction folder*: every page and sample also links to its folder in `pages/`, relative to the report (`../pages/{page}/Staves/3/`). These work only while the report is inside its prediction folder. In a PDF that is shared elsewhere they are dead, which is acceptable.

**Micro vs. per-sample** — Every aggregated number is micro-averaged (`finalize(merge(...))`). Every distribution statistic is computed over per-sample values. Every place that shows both says which is which.


## Header

The header says what was evaluated. It is enough to identify the prediction without opening any other file. This matters for PDF exports, which are read outside the workspace:

```yaml
model: zeus-ayce-2026-08-03
runner: cli (adapters/zeus.sh, batch size 32)
dataset: UFAL.OmniOMR 1.0
splits file: splits.json
split: test
level: Staves
input files: image.jpg
output files: transcription.musicxml, transcription.lmx
samples: 260 on 20 pages
predicted: 2026-12-04 13:58:51 UTC
evaluated: 2026-12-05 09:12:40 UTC
musibench: 0.1.0
prediction: predictions/zeus-ayce-2026-08-03__UFAL.OmniOMR__Staves__2026-12-04-135851
```

- **`runner`**: `musibot` shows the pipeline name, its version and the deployment URL. `external` says that the manifest was written by hand.
- **`samples`**: The number of samples that should have been predicted, as decided from the gold data (see *Sample* in [Domain model](domain-model.md)). If some pages of the split have no sample at this level, the header says so: `samples: 0 on 0 pages (OlimpicScanned has no page-level samples)`.
- **`evaluated`**: The time of the latest evaluation run. Each binding has its own time in the [Metrics](#metrics) table.
- **`header normalization`**: Shown when the [invisible header normalization](invisible-header-normalization.md) applied to the prediction: `header normalization: 61 of 260 predicted MusicXML files rewritten to the gold's invisible header (clef 41, key 30, time 12)`, with a link to that page.


## Warnings

This section appears only if there is something to warn about. It lists problems that make the numbers below less trustworthy:

```
! ser-lmx was computed with metric version 1.0.0, the installed version is 1.1.0.
  Its values are stale. Run `musibench evaluate` again to recompute them.
! The prediction is incomplete: 12 of 260 samples have no folder in pages/.
  They are counted as failures. Resume the prediction with `musibench predict --resume`.
! The prediction was made on UFAL.OmniOMR 1.0, the datasets folder holds 1.1.
```

The warnings come in this order: stale bindings, an incomplete prediction, a different minor version of the dataset, scores that could not be rendered (MuseScore not found, or a rendering that failed).


## Metrics

This table is a legend for the rest of the report. It has one row per value of every binding. It gives each value a short name, which is used as a column name in all the other tables:

| Column | Metric | Value | Gold file | Predicted file | Kind | Better | Version |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `NED` | `omr-ned` | NED | `transcription.musicxml` | `transcription.musicxml` | comparison | lower | 1.0.0 |
| `CS-notes` | `collabscore-edit-rate` | notes | `transcription.musicxml` | `transcription.musicxml` | comparison | lower | 1.0.0 |
| `CS-context` | `collabscore-edit-rate` | context | `transcription.musicxml` | `transcription.musicxml` | comparison | lower | 1.0.0 |
| `CS-lyrics` | `collabscore-edit-rate` | lyrics | `transcription.musicxml` | `transcription.musicxml` | comparison | lower | 1.0.0 |
| `TEDn` | `tedn` | total | `transcription.musicxml` | `transcription.musicxml` | comparison | lower | 1.0.0 |
| `SER` | `ser-lmx` | ser | `transcription.musicxml` | `transcription.lmx` | introspection | lower | 1.0.0 |

Below the table, each metric has one line that describes it, e.g. *"OMR-NED: normalized edit distance between the gold and the predicted score, computed by musicdiff."* The line links to the metric's page (e.g. [OMR-NED](metrics/omr-ned.md)) and says what the *size* of a sample counts for this metric (see [Samples](#samples)), e.g. *"Size: the notation size of the gold and the predicted score together."*

**Short names** — Each metric declares the short names of its values (see [Metrics API](metrics-api.md#what-a-metric-declares)). If the same metric is bound more than once, the extension of the gold file is added to tell them apart: `NED[mei]`, `NED[musicxml]`.

Introspection values are marked wherever they appear: the columns of introspection values are shown in grey, and they come after all comparison columns.


## Summary

The values of all bindings over the whole split, micro-averaged. The table has the same columns as the [Pages](#pages) and [Samples](#samples) tables. This way the split, the pages and the samples can be read with the same eyes:

```
                    |   NED | CS-notes | CS-context | CS-lyrics |  TEDn |   SER |
UFAL.OmniOMR, test  | 14.21 |     9.07 |      20.13 |     34.96 | 12.84 |  6.38 |
```

Below it is a coverage table. It says how many samples each predicted file and each binding actually counts. Without it, the numbers above cannot be read safely:

```
                         | evaluated | failed       | skipped (no gold) | no per-sample value |
transcription.musicxml   |       260 |   3 (1.15 %) |                 0 |                     |
  NED                    |       260 |   3          |                 0 |                   0 |
  CS-notes, CS-context   |       260 |   3          |                 0 |                   0 |
  CS-lyrics              |       260 |   3          |                 0 |                 219 |
  TEDn                   |       260 |   3          |                 0 |                   0 |
transcription.lmx        |       260 |   0 (0.00 %) |                 0 |                     |
  SER                    |       260 |   0          |                 0 |                   0 |
time                     | 31 min total, 7.2 s per sample, 260 of 260 timed |
```

### Values with nothing to measure

Every value is treated the same way, with no exceptions for particular values. A value that is a ratio (cost / normalizer) is aggregated by summing both parts over the samples (micro-averaging), and every sample takes part. A sample whose normalizer is 0 adds only its cost to the sum. It has no per-sample value of its own, because a ratio with a normalizer of 0 is undefined.

`CS-lyrics` is the typical case. It divides the number of lyric edits by the number of gold lyrics (see [CollabScore edit rates](metrics/collabscore.md)). Only 41 of the 260 staves have lyrics in the gold. The other 219 have 0 gold lyrics, so they have no per-sample value. Tables show `—` for them, or `FAIL` for the 2 that failed. They still take part in the split value:

- If the model predicted no lyrics on them, they add 0 edits and 0 gold lyrics. So the split value equals the value over the 41 staves with lyrics.
- If the model invented lyrics on a staff without them, those edits are added. Invented lyrics are an error of lyrics recognition, so they count.

The same applies to any other value and any other metric, e.g. SER on a staff whose gold has no tokens. The *no per-sample value* column says how many such samples there are. They are also left out of [Distributions](#distributions), which are over per-sample values.


## Distributions

One chart for each value (not each binding). It shows the per-sample values sorted from the best to the worst, so the reader sees the whole shape at once. Below the chart, the five statistics are written out with the micro-averaged value for contrast:

```
NED per sample (260 staves, sorted from best to worst)

100% |                                                   x  <- failed samples
     |                                                   x
 80% |                                                  xx
     |                                                  xx
 60% |                                                 xxx
     |                                                xxxx
 40% |                                            xxxxxxxx
     |                                   xxxxxxxxxxxxxxxxx
 20% |               xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx
     |     xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx
  0% +----------------------------------------------------
      ^   ^                    ^                    ^    ^
     min p10                 median                p90  max

min 0.00   p10 1.83   median 10.94   p90 33.52   max 100.00 (failed)
micro-averaged over the split: 14.21 (dashed line in the chart)
```

- The x axis is the rank of the sample. With many samples, one bar covers several samples and shows their maximum. Bars of failed samples are drawn in a different color. Samples without a per-sample value are not in the chart. The `CS-lyrics` chart has 41 bars, one of them a failure.
- The chart is drawn as an inline SVG when the report is built, so it prints as it is shown.
- The y axis always starts at 0, so that two charts can be compared by eye. It ends at the maximum value, rounded up.
- The micro-averaged value is drawn as a dashed horizontal line. Often it lies far from the median (here 14.21 against 10.94), because long staves weigh more and failures count fully. The chart makes this visible.
- For a level other than `Page`, a second, smaller chart shows the same for the per-page values (20 bars here).


## Scores

All scores of the split with their values, worst first by the primary value, like [Pages](#pages) one level up. A score is the group of pages with the same `title_description` and `author` in their `metadata.json` (see *SampleGroup* in [Domain model](domain-model.md)), and its values are micro-averaged over the samples of its pages:

```
score                                 | pages | samples | failed |   NED | CS-notes | CS-context | CS-lyrics |  TEDn |   SER |
Missa in C [Kyrie]                    |     2 |      24 |      2 | 30.44 |    20.85 |      39.12 |         — | 26.10 | 10.71 |
 unknown author                       |       |         |        |       |          |            |           |       |       |
Sonata I [G-Dur op. 40 Nr. 1]         |     5 |      68 |      1 | 16.02 |    10.33 |      22.40 |     41.18 | 14.87 |  7.02 |
 Muzio Clementi                       |       |         |        |       |          |            |           |       |       |
unknown title                         |     1 |       9 |      0 |  4.75 |     3.12 |       6.90 |         — |  4.02 |  1.66 |
 unknown author                       |       |         |        |       |          |            |           |       |       |
...
```

- The title is on the first line of the cell and the author on the second. `null` is shown as *unknown title* and *unknown author*, `false` as *no title* and *no author* (the metadata says that the field does not apply, e.g. to synthetic music). Pages without `metadata.json` count as `null` for both, so they all fall into the *unknown title, unknown author* row.
- The `pages` column counts the pages of the score that have samples, the `samples` column (left out at the `Page` level) the samples aggregated. `—` and `FAIL` follow the same rules as in [Pages](#pages).
- The section is left out when the split has a single score, e.g. when the dataset has no `metadata.json`: its only row would repeat the [Summary](#summary).
- The pages of each score are listed in `aggregates.json` (see [Prediction folder structure](prediction-folder-structure.md#aggregatesjson)). The same row limit as in [Pages](#pages) applies.


## Pages

All pages of the split with their values, worst first by the primary value. For a level other than `Page`, the values of a page are aggregated over its samples (micro-averaged), and the `samples` column says how many samples were aggregated.

This is the only table that shows the full page names. Long names wrap within the column.

```
                                      | samples | failed |   NED | CS-notes | CS-context | CS-lyrics |  TEDn |   SER |
dd8e642f-ff62-4b2a-b5a9-640fca0b3a52_ |      20 |      2 | 31.42 |    21.97 |      41.68 |         — | 27.93 | 11.24 |
 1bc80148-4f7e-4304-881d-0ce336584db8 |         |        |       |          |            |           |       |       |
5c5a6d8c-b434-4496-a9ac-67d518230273_ |      15 |      1 | 24.81 |    17.30 |      30.22 |     52.47 | 22.06 |  9.83 |
 918a0a32-43d2-4f0f-90bd-944aef42b750 |         |        |       |          |            |           |       |       |
...
e1543dc3-229d-43a0-9b3a-f9d17b89cf09_ |       4 |      0 |  3.09 |     1.94 |       5.03 |         — |  2.71 |  1.18 |
 f698e5a2-4628-4b63-b003-96d60565e705 |         |        |       |          |            |           |       |       |
```

**Pages with `—`** — A page whose samples all have no value for a column shows `—` in it (e.g. `CS-lyrics` on a page without lyrics). A page shows `FAIL` only if all of its samples failed. Otherwise, its value includes the failed samples as 100% errors, and the `failed` column shows how many there were.

**Many pages** — If there are more than 300 pages, only the 100 worst, the 100 around the median and the 100 best are shown. The rows left out are replaced by one row each: `… 412 pages left out …`. The full list is in `metrics/`, and the report links to it.

For the `Page` level, the `samples` column is left out, and this table is the only table of samples.


## Samples

Only for a level other than `Page`. The same table as for [Pages](#pages), but per sample. The same rules for sorting and leaving rows out apply:

```
                                    | size |   NED | CS-notes | CS-context | CS-lyrics |  TEDn |   SER |
dd8e642f-ff6…0ce336584db8 / 7       |  184 |  FAIL |     FAIL |       FAIL |      FAIL |  FAIL |  3.91 |
5c5a6d8c-b43…944aef42b750 / 12      |   97 |  FAIL |     FAIL |       FAIL |      FAIL |  FAIL |  5.02 |
dd8e642f-ff6…0ce336584db8 / 15      |   61 |  FAIL |     FAIL |       FAIL |      FAIL |  FAIL |  4.37 |
bf5ef9ce-00b…079adc124746 / 3       |  142 | 71.83 |    64.02 |      80.11 |         — | 66.29 | 28.36 |
...
1d507bc2-87e…1f616d09edf6 / 4       |   58 |  0.00 |     0.00 |       0.00 |         — |  0.00 |  0.00 |
```

A sample is shown as `page / subdivision`. The level is left out, because it is the same for the whole report.

**Size** — The normalizer of the primary value in that sample (for OMR-NED, the notation size of the gold and the predicted score together, see [OMR-NED](metrics/omr-ned.md)). It explains micro-averaging: a sample twice as large weighs twice as much in the page and split values. What the size counts depends on the metric (gold notes, gold tokens, gold boxes), and the description line of the metric in the [Metrics](#metrics) table says it.

Note that SER is not `FAIL` in the failed rows: the model produced `transcription.lmx` but not `transcription.musicxml` there. Failures are counted per predicted file.


## Samples to look at

Three best, three median and three worst samples by the primary value. Each one is shown as a card:

```
+-----------------------------------------------------------------------------+
| WORST 1 of 3   bf5ef9ce-00b…079adc124746 / 3   (link to pages/)             |
| NED 71.83  CS-notes 64.02  CS-context 80.11  TEDn 66.29  SER 28.36  2.9 s   |
|                                                                             |
| input image.jpg                                                             |
| +-------------------------------------------------------------------------+ |
| |  ~~~~~~~ staff crop ~~~~~~~                                             | |
| +-------------------------------------------------------------------------+ |
| gold transcription.musicxml (rendered)                                      |
| +-------------------------------------------------------------------------+ |
| |  ♩ ♩ ♫ ♩ | ♩. ♪ ♩ ♩ | ...                                               | |
| +-------------------------------------------------------------------------+ |
| predicted transcription.musicxml (rendered, edits highlighted)              |
| +-------------------------------------------------------------------------+ |
| |  ♩ ♩ [♩] ♩ | ♩ [♪] ♩ ♩ | ...                                            | |
| +-------------------------------------------------------------------------+ |
| edits: 3 notes substituted (pitch), 1 dot deleted, key signature missing    |
+-----------------------------------------------------------------------------+
```

**How samples are chosen**:

- Failed samples are left out. They are listed in [Failures](#failures), and otherwise the three worst would usually be failures with nothing to show.
- Samples without the gold file of the primary binding are left out.
- *Best* and *worst* are the first and last three in the order of the [Samples](#samples) table. Many samples often have a value of 0. The tie-break by size then prefers the largest perfect samples, which say more than an empty staff.
- *Median* are the three samples closest to the median rank (with 260 samples, ranks 129, 130 and 131).
- If there are fewer than 9 samples, each sample is shown once, in the first group it falls into.

**What a card shows** depends on the files of the primary binding. The rendering is provided by the metric (see [Report support](metrics-api.md#report-support) in Metrics API):

- *Transcription metrics* (OMR-NED, TEDn): the input image, and the gold and predicted scores rendered one below the other. For OMR-NED and the CollabScore edit rates, `musicdiff` marks the differences itself (`Visualization.mark_diffs` colors the edited objects red, in both scores). The marked music21 scores are written to MusicXML, which keeps the colors, and rendered to PNG with MuseScore, using the MuseScore utilities of the LMX library. `mark_diffs` also attaches a text label to each edit (*"changed pitch"*). The labels are left out of the rendering: several of them stack above one note and push the staff off the rendered image. The line below the renderings names the edits instead, by `musicdiff`'s own categories (`Visualization.get_edit_distances_dict`), e.g. *"edits: wrong note 32, wrong tuplet 4, wrong slur 2"*. TEDn shows the two renderings without marks.
- *Detection metrics* (mAP for layout and objects): the input image with boxes drawn over it, in three colors: matched, missed gold box (false negative), extra predicted box (false positive).
- *Sequence metrics* (SER for LMX): the gold and predicted token sequences aligned one above the other, with the edits highlighted.

When the predicted file of a card was changed by the [invisible header normalization](invisible-header-normalization.md), the card says what was changed (*"invisible header rewritten to the gold's: clef G2 → F4, key 0 → +2"*) and links the model's raw file. The rendering is of the normalized file, which the edits refer to. It looks the same as the raw file would, because the normalization keeps the notes on their staff lines and changes only objects that are not drawn.

**Which scores are rendered** — The MuseScore utilities of LMX render one staff or one grandstaff, so a score is rendered when it has one part. A card of a score with several parts (a system of several instruments, a page) shows the input image, its values and the line of edits, and says that the score was not rendered (see [Open questions](#open-questions)). If MuseScore is not found (see [Setting up Musibench](setting-up-musibench-on-your-machine.md#rendering-scores-and-printing-the-pdf)), no card is rendered, and the [Warnings](#warnings) say so.

The cards use only the primary value. The other bindings have their own examples in [Metric-specific analyses](#metric-specific-analyses), if the metric provides them.


## Metric-specific analyses

One subsection for each metric that provides an analysis. The analysis works on the diagnostics in `metrics/`. Examples:

**SER for LMX: tokens most often involved in edits**

```
token          | gold count | substituted | deleted | inserted | edit rate |
beam:end       |       4120 |         212 |      96 |       41 |    8.47 % |
dot            |        903 |          12 |      58 |       19 |    9.86 % |
tied:start     |        377 |           4 |      44 |        9 |   15.12 % |
eighth         |       6884 |         301 |      22 |       30 |    5.13 % |
...
```

The table is sorted by the number of edits, and *edit rate* is edits divided by gold count. Tokens that occur only in the prediction have no gold count and are listed separately.

**OMR-NED: edits by kind** — the edit distance of the split broken down by `musicdiff`'s own categories (wrong pitch, wrong duration, wrong accidental, wrong beam, wrong clef, wrong lyric, …). It shows which kind of error costs the model the most.

**mAP for layout and objects: per class** — AP50 and AP50-95 for each class, with the gold count, so that a poor rare class is not hidden by the mean.


## Failures

All samples that failed for some predicted file, grouped by the file and sorted by sample. The error comes from `execution.json`:

```
transcription.musicxml — 3 failed of 260 (1.15 %)

sample                              | reason        | error
5c5a6d8c-b43…944aef42b750 / 12      | missing file  | exit code 1: lmx-to-musicxml: tied:stop without a preceding tied:start
dd8e642f-ff6…0ce336584db8 / 7       | cannot parse  | XML syntax error: mismatched tag <measure> at line 412
dd8e642f-ff6…0ce336584db8 / 15      | cannot parse  | music21: measure 3 has duration 5.0, expected 4.0

transcription.lmx — 0 failed of 260
```

- **`reason`**: `missing file` (no output file, or no sample folder at all) or `cannot parse` (the metric refused the file).
- **`error`**: The error from `execution.json`, followed by the parse errors of the bindings that read the file, each on its own line and prefixed by the metric name. Each error is shortened to at most 3 lines and 400 characters. The full text is in `execution.json`, linked from the sample.


## Time

The *time* values in more detail than the [Summary](#summary):

```
total 31 min 12 s   mean 7.2 s per sample   timed 260 of 260
runner cli, batch size 32: every sample of a call has the same time,
so the slowest samples are not listed.
```

With a batch size of 1, or with the `musibot` runner, each sample has its own time. The section then also lists the slowest samples:

```
total 41 min 05 s   mean 9.5 s per sample   median 8.1 s   timed 260 of 260

slowest samples
dd8e642f-ff6…0ce336584db8 / 7       | 41.3 s | FAIL
bf5ef9ce-00b…079adc124746 / 3       | 18.0 s |
8136b106-628…65c81818d642 / 11      | 16.4 s |
```

The time of a call is split evenly among its samples (see [Prediction folder structure](prediction-folder-structure.md#executionjson)). Timing is only comparable between predictions made on the same hardware. For Musibot, it also includes network and queuing overhead.


## File format

The report is **one self-contained HTML file**. CSS is inline in a `<style>` element, images are embedded as `data:` URIs (PNG) or inline `<svg>` elements, and the file loads nothing from the network or from other files. It can be copied, mailed or attached to a release page and still shows everything. The links to `pages/` are the only exception, see [Conventions](#conventions).

The report is **static**: all content is computed when the report is built, and there is no JavaScript. The only interactive elements are `<a href>` links. There are no tooltips, no collapsed sections and no sorting by clicking. Everything the reader needs must be visible on the page, so that the printed report says the same as the one on screen.

The report is **made to be printed**. A print stylesheet (`@media print`):

- starts every top-level section on a new page,
- repeats table headers on every page (`thead { display: table-header-group }`),
- does not break a sample card or a chart across pages (`break-inside: avoid`),
- prints links as normal text, without underlines.

**The PDF** is printed from the HTML with headless Chromium. Musibench runs it after building the HTML:

```bash
chromium --headless --no-pdf-header-footer \
    --print-to-pdf=reports/report.pdf reports/report.html
```

The PDF is the whole report, with no limit on its length: a large split can give a PDF of 30 pages or more. This is the simplest way to get a PDF identical to what the browser prints. It needs no Python dependency, and the report has no JavaScript to wait for. If Chromium (or Google Chrome) is not found (see [Setting up Musibench](setting-up-musibench-on-your-machine.md#rendering-scores-and-printing-the-pdf)), Musibench builds only the HTML and says how to get the PDF. Anyone can also print the HTML from their browser by hand.

**Images** are embedded at the size they are shown: input images are scaled down to at most 1600 pixels wide and stored as JPEG, renderings as PNG. A report of 9 cards stays around a few megabytes.

Both files are in `reports/`:

```
reports/
├── report.html        (self-contained)
└── report.pdf         (printed from report.html, if Chromium is available)
```


## Open questions

- **Rendering page-level samples** — the MuseScore utilities in LMX render one staff (or grandstaff) into one wide PNG. Page-level transcriptions need a page render, and a check that MuseScore keeps the `color` attributes of the notes that `musicdiff` marked in that case too.
- **Metadata groups** — once grouping by other page metadata exists (see [Rough edges](rough-edges.md#v2-features)), a table like [Scores](#scores) with one row per `clarity` or `notation_complexity` value fits next to it.
