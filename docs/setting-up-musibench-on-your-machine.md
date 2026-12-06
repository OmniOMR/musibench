# Setting up Musibench on your machine

Requires **Python 3.12** or newer (the version `musicdiff` 6.0 needs) and git. Ubuntu 24.04 and newer ship it as `python3`; check with `python3 --version`. Installing Musibench downloads about 400 MB of dependencies, most of it music21 and numpy.

The goal is to get the `musibench` CLI working. While the package can be installed globally, it's better to install it into a virtual environment.

You can either install it for usage, or for development.

**As a Musibench user:** Create a folder called `musibench`, create a virtual environment in it and install the latest release from this repository.

```bash
# set it up
mkdir musibench
cd musibench
python3 -m venv .venv
.venv/bin/pip install 'musibench @ git+https://github.com/OmniOMR/musibench.git'

# test it
source .venv/bin/activate
musibench --help
```

To install a specific release instead of the latest commit, add its tag to the URL, e.g. `git+https://github.com/OmniOMR/musibench.git@v0.1.0` (see [Versioning and releases](versioning-and-releases.md)).

**As a Musibench developer:** Clone the repository (or your fork of it), create a virtual environment with Python 3.12 and install the local clone into the venv in editable mode, with the development tools:

```bash
# set it up
git clone git@github.com:OmniOMR/musibench.git
cd musibench
python3.12 -m venv .venv
.venv/bin/pip install -e '.[dev]'

# test it
source .venv/bin/activate
musibench --help
```

Use Python 3.12, the lowest supported version, so that code needing something newer fails on your machine rather than in CI. The checks that CI runs (`.github/workflows/checks.yml`) are:

```bash
.venv/bin/python -m pytest
.venv/bin/python -m ruff check .
.venv/bin/python -m ruff format --check .
.venv/bin/python -m mypy
```

The cloned repository is also a workspace: `datasets`, `adapters` and `predictions` are git-ignored, so you can set them up in it as described below.


## Setting up datasets

Then, in order to perform any evaluation, Musibench needs ground truth datasets in the [Musicorpus format](https://github.com/OmniOMR/musicorpus). These must be set up manually (check the [list of Musicorpus datasets](https://github.com/OmniOMR/musicorpus#datasets)). You can either set up a local copy, or symlink a folder where you already have them set up. Either way, Musibench expects that the `datasets` folder relative to the current working directory will contain Musicorpus datasets (it will be the `root/ 🫜` folder as described in the [Musicorpus specification](https://github.com/OmniOMR/musicorpus/blob/main/spec/musicorpus-specification.md#root-directory-)).

**Setting up new copy:** Create the `datasets` folder and download datasets into it:

```bash
mkdir datasets

# download or convert datasets of your choosing to form:
#
# datasets/CVC.Dolores
# datasets/UFAL.OmniOMR
# datasets/UFAL.OlimpicSynthetic
# datasets/UFAL.OlimpicScanned
```

**Linking an existing folder:** Create a symlink, e.g. to a folder at `~/musicorpus`:

```bash
ln -s ~/musicorpus datasets
```


## Where results go

Musibench writes its results next to the `datasets` folder, creating the folder when needed: `predictions` (one folder per prediction, together with its metrics and reports). Scripts that wrap your local models go into an `adapters` folder (see [Performing prediction with local models](performing-prediction-with-local-models.md)). Metrics whose reference implementation needs a Python environment of its own install it into a `metric-environments` folder, when you ask for it (see [Metric environments](metric-environments.md)). See [Prediction folder structure](prediction-folder-structure.md) for the whole layout.

If you will run models deployed to Musibot, put the deployment URL and your API token into a `.env` file in the same folder (see [Performing prediction with Musibot](performing-prediction-with-musibot.md)).


## Rendering scores and printing the PDF

Two programs are optional. Without them, the report is still built, only with less in it:

- **MuseScore 4** renders the gold and predicted scores in the report's [sample cards](report-structure.md#samples-to-look-at). Musibench uses the MuseScore utilities of the LMX library, which are tested with MuseScore 4.6.5. Without MuseScore, the cards show the input image and the values only.
- **Chromium** (or Google Chrome) prints the report to `reports/report.pdf`. Without it, only `reports/report.html` is written, and you can print it from your browser.

Musibench looks for them on your `PATH`, as `mscore`, `musescore`, `musescore4` or `mscore4portable`, and as `chromium`, `chromium-browser`, `google-chrome` or `google-chrome-stable`. To use a particular one, such as the MuseScore AppImage, give its path in the `MUSESCORE` or `CHROMIUM` variable, in the `.env` file or in the environment:

```bash
# .env
MUSESCORE=/opt/MuseScore-Studio-4.6.5.253511702-x86_64.AppImage
CHROMIUM=/usr/bin/chromium
```

The value `none` turns either one off, e.g. to build reports faster.
