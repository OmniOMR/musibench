# Musibot signatures

How Musibench reads a Musibot pipeline's [signature](https://github.com/OmniOMR/musibot/blob/main/docs/signatures.md) to decide whether the pipeline can be used for a prediction, at which subdivision level, which files it is sent and which of its outputs are evaluated. The user-facing side is [Performing prediction with Musibot](performing-prediction-with-musibot.md#which-pipelines-can-be-used); this page is the specification that `prediction/signatures.py` implements.

A signature is two lists of path patterns, `input` and `output`. A path segment may be a slot: `{}` and `{name}` (one instance), `{*}` and `{*name}` (a set of instances). A trailing `?` marks an optional entry. Musibot itself does not know what `Staves/` means; Musibench does, from the [Musicorpus specification](https://github.com/OmniOMR/musicorpus/blob/main/docs/musicorpus-specification/musicorpus-specification.md), and that is what lets it map a signature onto samples.

Single models deployed to Musibot appear as implicit pipelines with the model's own signature, and are read by the same rules.


## Reading a pattern

Each pattern, without its `?`, has one of two shapes:

| Shape | Example | Level |
| --- | --- | --- |
| a file name | `image.jpg` | `Page` |
| `{Level}/{slot}/{file name}`, where `{Level}` is `Staves`, `Grandstaves` or `Systems` and `{slot}` is any of the four slot forms | `Staves/{s}/image.jpg` | that level |

A file name is a single path segment without braces. An input of any other shape (a slot in the file name or the first segment, nested subdivisions, a folder that is not a subdivision level) makes the pipeline **not usable**: *reads a path Musibench does not understand: `...`*. An output of any other shape is not a file of the sample, and is treated like the other intermediate files (see below).


## When a pipeline can be used

Musibench evaluates a model on one subdivision level: what comes out of a sample is compared with the gold data of the same sample (see [Who are the users](who-are-the-users.md#observations)). So, taking the patterns of the signature:

1. **It has at least one required input**, and Musibench understands every input. Otherwise: *reads no file of a sample* (all its inputs are optional, or it has none), or the path it does not understand.
2. **All inputs are at one level**, the *level of the pipeline*. Otherwise: *reads several subdivision levels at once* (e.g. `pmcg-glue`: `layout.json` and `Staves/{*}/...`).
3. **At a subdivision level, all inputs use one named slot**, the *sample slot*: all `{s}`, or all `{*s}`. Otherwise: *its inputs are not tied to one sample*, for an anonymous slot (`{}`, `{*}`, whose outputs cannot be matched to the input) or for two different slots (two instances at once). A `{*s}` slot is sent a set of one instance: the sample itself.
4. **It writes at least one required file of the sample**: at `Page` level an output that is a file name, at a subdivision level an output `{Level}/{sample slot}/{file name}` with the same level and the same slot, in both cases without `?`. Otherwise: *writes nothing at the level it reads* (e.g. `pmcg-slice`: `image.jpg` in, `Staves/{*}/image.jpg` out), or, if all such outputs are optional, *may write nothing at the level it reads*.

The checks run in this order, and the first that fails is the reason shown by `musibench musibot-pipelines`.


## What a usable pipeline means for a prediction

**Level.** The prediction's subdivision level is the level of the pipeline. It is never chosen by the user.

**Inputs.** The required inputs, by file name, are the prediction's `input_files`: the samples of the split that lack one of them are not selected, as for any prediction. **Optional inputs are not sent.** A sample folder in the dataset also holds the gold data, so sending whatever optional file happens to be there could hand the model the answer; a pipeline that is better with an optional input is evaluated without it.

**The Musibot page.** Each sample is one Musibot page, holding the sample's input files at the paths the signature expects: `image.jpg` for a page, `Staves/3/image.jpg` for staff `3`, with the sample's own instance name in the slot.

**Outputs.** The outputs of the sample are the file names of the outputs of rule 4, required or optional. The required ones are the prediction's `output_files` when it starts. **An optional output (`?`) is declared once a sample has produced it**: `musibench predict` adds it to the `output_files` in `prediction.json` at the end of a run (and of `--resume`) if at least one sample has it, and from then on a sample without it counts as a failure of that file. A pipeline that may write `transcription.lmx` is then evaluated on LMX only if it actually wrote some, rather than failing every sample on a file it never meant to write. A sample is complete, and is not sent again by `--resume`, when it has every required output.

**What else the pipeline wrote is kept where it is the sample's own.** All the files of the Musibot page except the uploaded inputs are downloaded, and the sample's folder in `pages/` is replaced by them:

- At `Page` level, every file goes into the page folder at its path, including intermediate files at other levels, such as the staves `mzk-page` cut out (`Staves/{*s}/...`). They are never evaluated: they are the pipeline's own instances, numbered by the pipeline, not the gold's, and `musibench check` does not look below the prediction's level.
- At a subdivision level, only the files in the sample's own folder (`Staves/3/...` for staff `3`) are kept. A file elsewhere in the Musibot page, such as a page-level `layout.json` written by a staff-level pipeline, would be written by every staff of the gold page into the same place, so it is dropped, and the run prints how many files were.

**Errors.** A sample whose pipeline failed, or that kept failing for network reasons after the retries of the Musibot client, gets the error in its `execution.json` and the run goes on. An error that would fail every sample ends the run: an invalid token (`401`, `403`) or a pipeline that is no longer available. The pipeline is also looked up in the listing before anything is sent, which catches both before a prediction folder is created.

**The deployment.** `MUSIBOT_URL` is the address of the web UI, as its users know it; the API is at `api` under it (`https://quest.ms.mff.cuni.cz/musibot/api`). `--resume` runs on the deployment recorded in `prediction.json`, with the `MUSIBOT_TOKEN` of the workspace.


## Examples

The pipelines of the OMR deployment at the time of writing:

| Signature | Usable | Level | Inputs | Outputs |
| --- | --- | --- | --- | --- |
| `image.jpg` → `layout.json`, `Staves/{*s}/image.jpg`, `Staves/{*s}/transcription.musicxml`, `Staves/{*s}/transcription.lmx?`, `transcription.musicxml` (`mzk-page`) | yes | `Page` | `image.jpg` | `layout.json`, `transcription.musicxml` |
| `Staves/{staff}/image.jpg` → `Staves/{staff}/transcription.musicxml`, `Staves/{staff}/transcription.lmx` (`ayce`) | yes | `Staves` | `image.jpg` | `transcription.musicxml`, `transcription.lmx` |
| `Staves/{*s}/image.jpg` → `Staves/{*s}/transcription.musicxml`, `Staves/{*s}/transcription.lmx?` (`mzk-staff`) | yes | `Staves` | `image.jpg` | `transcription.musicxml`, `transcription.lmx?` |
| `image.jpg` → `layout.json` (`dvorak-ola`) | yes | `Page` | `image.jpg` | `layout.json` |
| `image.jpg`, `layout.json` → `Staves/{*}/image.jpg` (`pmcg-slice`) | no: writes nothing at the level it reads | | | |
| `layout.json`, `Staves/{*}/image.jpg`, `Staves/{*}/transcription.musicxml` → `transcription.musicxml` (`pmcg-glue`) | no: reads several subdivision levels at once | | | |
