# Performing prediction with Musibot

This guide shows how to run a model deployed to [Musibot](https://github.com/OmniOMR/musibot) over a dataset, so that its outputs can be evaluated. Unlike [local models](performing-prediction-with-local-models.md), there is nothing to install or wrap: Musibench talks to Musibot directly. The result is a *Prediction*: a folder in `predictions/` (see [Prediction folder structure](prediction-folder-structure.md)).

It assumes you have [set up Musibench](setting-up-musibench-on-your-machine.md) and have the dataset in your `datasets` folder.


## Step 1: Tell Musibench where Musibot is

You need two things from whoever runs the Musibot deployment:

- **the URL** of the deployment — the address where you open its web UI in the browser,
- **an API token**.

Put both into a `.env` file in your Musibench folder:

```bash
# The Musibot deployment to run predictions on (the web UI address)
MUSIBOT_URL=https://quest.ms.mff.cuni.cz/musibot/

# Your API token, issued by the administrator of the deployment
MUSIBOT_TOKEN=your-api-token
```

If you cloned the Musibench repository, copy the `.env.example` file and fill in your values. The `.env` file is git-ignored, so your token is not committed. The same two values can also be given as environment variables, which take precedence over the file.

Check that it works by listing what the deployment offers:

```bash
musibench musibot-pipelines
```

```
Pipelines at https://quest.ms.mff.cuni.cz/musibot/

PIPELINE                           LEVEL    INPUT      OUTPUTS
mzk-page@2                         Page     image.jpg  layout.json, transcription.musicxml
mzk-staff@1                        Staves   image.jpg  transcription.musicxml, transcription.lmx?
ayce-long@2026-08-03-192253-final  Staves   image.jpg  transcription.musicxml, transcription.lmx
pmcg-slice@1                       not usable: writes nothing at the level it reads
pmcg-glue@1                        not usable: reads several subdivision levels at once
...
```

Musibench reads the subdivision level, the input and the outputs from the pipeline's Musibot [signature](https://github.com/OmniOMR/musibot/blob/main/docs/signatures.md), so you do not have to specify them. Pipelines that cannot be evaluated on their own are listed as *not usable*, together with the reason (see [Which pipelines can be used](#which-pipelines-can-be-used)). An output marked `?` is optional: it is evaluated if the pipeline writes it for at least one sample. Single models deployed to Musibot are listed too (like `ayce-long` above) and can be used the same way as pipelines.


## Step 2: Run the prediction

Name the pipeline as `name@version` and the dataset:

```bash
musibench predict --pipeline mzk-page@2 --dataset UFAL.OmniOMR
```

That's all. Musibench goes through all pages of the OmniOMR test split and, for each one, uploads its `image.jpg` to Musibot, runs the pipeline, downloads the outputs into the prediction folder and deletes the page from Musibot again. Several samples are in flight at once (see `--concurrency` below).

It prints a line for each sample as Musibot returns it, with the error if the pipeline failed on it, and a summary at the end:

```
Prediction: predictions/mzk-page-2__UFAL.OmniOMR__Page__2026-12-04-135851
[1/20] 11ccf60d-…_519e029d-… in 48 s, failed: No staves found in the image
[2/20] 1d507bc2-…_319410a3-… in 51 s
...

Predicted 20 samples of UFAL.OmniOMR (test split, Page level) with mzk-page@2 in 4 min
  19 complete
   1 missing layout.json
   1 missing transcription.musicxml
```

The prediction is written to `predictions/mzk-page-2__UFAL.OmniOMR__Page__2026-12-04-135851/` and is ready to be [evaluated](evaluating-a-prediction.md).

A staff-level pipeline works the same way. Each staff is a sample, sent to Musibot on its own:

```bash
musibench predict --pipeline mzk-staff@1 --dataset UFAL.OmniOMR
```


## What Musibench records for you

For every sample, Musibench writes an [`execution.json`](prediction-folder-structure.md#executionjson) next to the outputs with:

- **the time** of the whole round trip: upload, waiting in Musibot's queue, the pipeline itself, download. It depends on how busy the deployment is, so it is even more orientational than for local models.
- **the error** Musibot reported, if the pipeline failed on the sample (e.g. `No staves found in the image`).

A failed sample does not stop the run. When evaluated, every missing output counts as a 100% error and is counted by the *failures* metric (see [Metrics API](metrics-api.md#failures)).

Network trouble (a dropped connection, a restarting deployment, a busy server answering `429`) is waited out and retried for about a quarter of an hour before the sample is counted as failed. An invalid token or an unknown pipeline stops the run immediately.


## Options

| Option | Meaning |
| --- | --- |
| `--pipeline` | The Musibot pipeline (or model) as `name@version`, e.g. `mzk-page@2`. |
| `--dataset` | Folder name of the dataset in `datasets/`, e.g. `UFAL.OmniOMR`. |
| `--split` | Split to predict. Default `test`. |
| `--splits-file` | Splits file in the dataset root. Default `splits.json`. |
| `--model` | Name of the model in reports and the prediction folder name. Default `{pipeline name}-{version}`, e.g. `mzk-page-2`. |
| `--concurrency` | How many samples are processed by Musibot at once. Default 4. Ask the administrator how many workers the deployment has; more samples in flight than workers only makes the queue longer. |

The pipeline, the deployment URL (never the token) and the other options are recorded in the prediction's `prediction.json`.

**The run was interrupted?** Resume it. Musibench sends to Musibot only the samples that are still missing an output:

```bash
musibench predict --resume predictions/mzk-page-2__UFAL.OmniOMR__Page__2026-12-04-135851
```


## Which pipelines can be used

Musibench evaluates a model on one subdivision level: what comes out of a sample is compared with the gold data of the same sample (see [Who are the users](who-are-the-users.md#observations)). So a pipeline can be used when its signature reads files of one sample and writes files of the same sample:

- `image.jpg` → `transcription.musicxml` — a page-level pipeline,
- `Staves/{s}/image.jpg` → `Staves/{s}/transcription.musicxml` — a staff-level pipeline (and the same with `{*s}`: Musibench sends it a set of one staff).

**Intermediate outputs at other levels are kept for inspection, but not evaluated.** `mzk-page` also writes the staves it cut out of the page and their transcriptions (`Staves/{*s}/...`). Musibench downloads them into the prediction's `pages/` folder along with everything else, e.g. `pages/{page}/Staves/3/transcription.musicxml`, so you can look at how a staff was transcribed before the pipeline glued the staves into the page-level score. They are never evaluated: these are the pipeline's own staves, numbered by the pipeline, so `Staves/3` here is not necessarily staff `3` of the gold data.

**Pipelines that only cross levels cannot be used**, such as `pmcg-slice` (page in, staves out) or `pmcg-glue` (staves in, page out). Evaluate the pipeline they are a part of instead.

The exact rules, including optional inputs (never sent, because the sample folder also holds the gold) and optional outputs, are in [Musibot signatures](musibot-signatures.md).


## Your data leaves your machine

The input images of the split are uploaded to the Musibot deployment. Musibench deletes each Musibot page as soon as its outputs are downloaded, but if your dataset is private or its license does not allow sharing, make sure the deployment is one you are allowed to send it to.
