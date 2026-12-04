# Setting up Musibench on your machine

Requires Python to be installed (TODO: specify python version).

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

**As a Musibench developer:** Clone the repository (or your fork of it), create a virtual environment and install the local clone into the venv in editable mode:

```bash
# set it up
git clone git@github.com:OmniOMR/musibench.git
cd musibench
python3 -m venv .venv
.venv/bin/pip install -e .

# test it
source .venv/bin/activate
musibench --help
```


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

Musibench writes its results next to the `datasets` folder, creating the folders when needed: `predictions` (one folder per prediction, together with its metrics and reports) and `comparisons` (one folder per comparison of multiple predictions). Scripts that wrap your local models go into an `adapters` folder (see [Performing prediction with local models](performing-prediction-with-local-models.md)). See [Prediction folder structure](prediction-folder-structure.md) for the whole layout.

If you will run models deployed to Musibot, put the deployment URL and your API token into a `.env` file in the same folder (see [Performing prediction with Musibot](performing-prediction-with-musibot.md)).
