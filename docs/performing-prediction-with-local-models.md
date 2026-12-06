# Performing prediction with local models

This guide shows how to run a model installed on your machine over a dataset, so that its outputs can be evaluated. We'll use [Zeus](https://github.com/OmniOMR/zeus), a staff-level image-to-MusicXML model, as the example. The result is a *Prediction*: a folder in `predictions/` (see [Prediction folder structure](prediction-folder-structure.md)).

It assumes you have [set up Musibench](setting-up-musibench-on-your-machine.md) and have the dataset in your `datasets` folder.


## How it works

Musibench does not import or install your model. It runs a command you give it and appends a list of sample folders to it:

```
your-command SAMPLE_DIR [SAMPLE_DIR ...]
```

Each **`SAMPLE_DIR`** is a folder for one sample (one page, or one staff, etc.) containing a copy of its input file, typically `image.jpg`. Your model reads the input and writes its outputs next to it, e.g. `transcription.musicxml`. That's the whole contract.

Musibench passes the samples in batches (32 per call by default), so a model that can process many images at once loads only once per batch.

Your model probably doesn't follow this contract out of the box, so you write a few lines of shell script that translate it into your model's CLI. Below is such a script for Zeus.


## Step 1: Wrap your model in a script

Given images, `zeus predict` writes `image.musicxml` (and `image.lmx` with `--lmx`) next to each `image.jpg`. That's almost what Musibench wants, except that Musibench expects `transcription.musicxml` and `transcription.lmx`. So the script calls Zeus on all the images at once and renames the outputs.

Adapter scripts live in the `adapters` folder of your Musibench folder (it is git-ignored, so even when working on a clone of the Musibench repository, your adapters stay yours). Save this one as `adapters/zeus.sh`:

```bash
#!/usr/bin/env bash
# Runs Zeus on a batch of samples for Musibench.
# Usage: zeus.sh SAMPLE_DIR [SAMPLE_DIR ...]
set -u

images=()
for dir in "$@"; do
    images+=("$dir/image.jpg")
done

# Zeus writes image.musicxml and image.lmx next to each image
~/zeus/.venv/bin/zeus predict \
    --model-snapshot ~/zeus/models/ayce-2026-08-03.model \
    --lmx \
    --quiet-tf \
    "${images[@]}"
status=$?

# Musibench expects transcription.musicxml and transcription.lmx
for dir in "$@"; do
    for ext in musicxml lmx; do
        if [ -f "$dir/image.$ext" ]; then
            mv "$dir/image.$ext" "$dir/transcription.$ext"
        fi
    done
done

exit $status
```

```bash
chmod +x adapters/zeus.sh
```

The script renames whatever Zeus managed to write, even when Zeus fails. When Zeus cannot decode its prediction for an image into MusicXML, it still writes the LMX, carries on with the other images, and exits with code 1 at the end. That sample then fails for MusicXML but is still evaluated for LMX.

**Tip:** Musibench *appends* the sample folders to your command, so your adapter can take its own arguments first. Replace the hard-coded snapshot with `snapshot="$1"; shift` at the top of the script, and one adapter serves all your Zeus snapshots: `-- adapters/zeus.sh ~/zeus/models/ayce-2026-08-03.model`.

**If your model takes one file at a time**, loop over the folders:

```bash
#!/usr/bin/env bash
for dir in "$@"; do
    my-staff-omr "$dir/image.jpg" -o "$dir/transcription.musicxml"
done
```


## Step 2: Run the prediction

```bash
musibench predict \
    --model zeus-ayce-2026-08-03 \
    --dataset UFAL.OmniOMR \
    --level Staves \
    --output transcription.musicxml \
    --output transcription.lmx \
    -- adapters/zeus.sh
```

Everything after `--` is your command. Musibench goes through all staves of the OmniOMR test split, 32 at a time, and for each batch calls:

```
adapters/zeus.sh /tmp/musibench-xyz/{page}/Staves/2 /tmp/musibench-xyz/{page}/Staves/4 ...
```

The sample folders are temporary and hold **copies** of the gold input files, so your model can neither read the gold transcriptions nor accidentally write into the dataset. After the call, Musibench moves everything your model wrote into the prediction folder. That includes subfolders: a page-level model may write its intermediate staff-level results into e.g. `Staves/3/` of the sample folder, and they are kept for inspection, but not evaluated (see [Prediction folder structure](prediction-folder-structure.md#pages)).

It prints a line after each call, and a summary when it finishes:

```
Prediction: predictions/zeus-ayce-2026-08-03__UFAL.OmniOMR__Staves__2026-12-04-135851
[1/9] 32 samples in 22 s, exit code 1, 1 missing an output
[2/9] 32 samples in 19 s
...
[9/9] 4 samples in 16 s

Predicted 260 samples of UFAL.OmniOMR (test split, Staves level) in 9 calls, 3 min
  257 complete
    3 missing transcription.musicxml
```

That's it. The prediction is ready to be [evaluated](evaluating-a-prediction.md).


## What Musibench records for you

For every sample, Musibench writes an [`execution.json`](prediction-folder-structure.md#executionjson) next to the outputs with:

- **the time**, which gives you the *time* metric without implementing anything. It is the duration of the call divided by the number of samples in it.
- **the error**, if the call failed: the exit code and the last lines of the command's error output, attached to the samples of that call that are missing an output. The error output belongs to the whole call, so with batches larger than one it may describe other samples of the call too. The standard output of the command is not kept.

A failed call is not a problem for the run: Musibench moves on to the next batch. When evaluated, every missing output counts as a 100% error and is counted by the *failures* metric (see [Metrics API](metrics-api.md#failures)).

The time is **orientational**. It includes starting your model once per call and it depends on your hardware. Use it to spot rough speed differences, not to report precise speeds.


## Choosing the batch size

`--batch-size` sets how many samples go into one call (default 32).

- **Larger batches** are faster for models that load slowly (Zeus spends several seconds loading TensorFlow and the weights on every call). But if a call crashes, all its samples fail.
- **`--batch-size 1`** calls your command once per sample. It is slow for such models (hours for a split with thousands of staves), but the time is measured per sample and a crash costs only one sample.

Musibench's batch size only decides how many samples one call gets. How your model processes them internally (e.g. Zeus's own `--batch-size` for the GPU) is up to your script.


## Options

| Option | Meaning |
| --- | --- |
| `--model` | Name of the model, including its version, e.g. `zeus-ayce-2026-08-03`. It appears in reports and starts the prediction folder name, so make it specific and path-safe (letters, digits, `-`, `_`, `.`). |
| `--dataset` | Folder name of the dataset in `datasets/`, e.g. `UFAL.OmniOMR`. |
| `--split` | Split to predict. Default `test`. |
| `--splits-file` | Splits file in the dataset root. Default `splits.json`. |
| `--level` | `Page`, `Staves`, `Grandstaves` or `Systems`. Required: a model handed the wrong level does not crash, it produces nonsense. |
| `--input` | Gold file copied into each sample folder. Repeatable. Default `image.jpg`. Use e.g. `image.distorted.jpg` to predict from an image variant. |
| `--output` | File the model is expected to produce. Repeatable. |
| `--batch-size` | Number of sample folders per call. Default 32. |
| `--timeout` | Seconds after which a call is killed and its samples without outputs counted as failed. Default: no limit. |

The options, including the command, are recorded in the prediction's `prediction.json`, so you can always see how a prediction was produced.


## When something goes wrong

**Many samples miss an output, and there are unexpected files** — the summary warns about files your command wrote next to the inputs that you did not declare with `--output` (files in subfolders are intermediate outputs and do not trigger it). That is usually a naming problem: e.g. a script that forgot to rename `image.musicxml` to `transcription.musicxml`. Look into one sample folder in the prediction's `pages/`.

**Every sample fails** — run your script by hand on one sample to see the error:

```bash
mkdir -p /tmp/try && cp datasets/UFAL.OmniOMR/{page}/Staves/2/image.jpg /tmp/try/
adapters/zeus.sh /tmp/try && ls /tmp/try
```

**The run was interrupted** — resume it. Musibench runs the command again only for samples that are still missing an output, with the command and options recorded in `prediction.json`, and replaces what those samples had in `pages/`. Samples whose call had finished are kept, and an interrupted call leaves nothing behind:

```bash
musibench predict --resume predictions/zeus-ayce-2026-08-03__UFAL.OmniOMR__Staves__2026-12-04-135851
```


## Predictions produced without Musibench

If you want full control over how your model runs, you can produce the predictions yourself and still evaluate them: create a folder in `predictions/`, write its `prediction.json` by hand with `"runner": "external"`, and put the outputs into `pages/` following [Prediction folder structure](prediction-folder-structure.md). Then check it:

```bash
musibench check predictions/my-own-prediction
```

This validates the folder against the dataset and prints the same summary as above. Musibench decides which samples should have been predicted from the gold data, not from your folder, so samples you left out count as failures. Timing is only available if you write `execution.json` files yourself.
