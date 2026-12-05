# Metric environments

Most metrics run inside Musibench's own Python environment: their reference implementation is a library that Musibench depends on (see [Architecture](architecture.md#reference-code)). A **metric environment** is for a metric whose reference implementation cannot be installed there. Musibench then runs it as a separate program, in a virtual environment of its own, and talks to it only through its command line.

No v1 metric needs one. They are planned now because three cases came close:

- **Conflicting versions.** CollabScore's published numbers were made with `musicdiff` 5.x, while OMR-NED uses 6.0, and one environment can hold only one of them. We chose 6.0 for both (see [CollabScore](metrics/collabscore.md#musicdiff-version)), but reproducing their numbers exactly would need `musicdiff` 5.2 in an environment of its own.
- **Incompatible licenses.** The [MTN](metrics/mtn.md#why-it-is-shelved) reference implementation is GPL-3.0. Musibench is Apache-2.0 and must not import it, but it may run it as a separate program.
- **Heavy or unusual dependencies.** The reference implementation of mAP (not chosen yet) may come with dependencies that a user evaluating transcriptions should not have to install, or that pin versions Musibench cannot follow.


## What a metric environment is

A metric environment is a folder created on the user's machine from a **recipe** that Musibench ships. It holds:

- a virtual environment, with its own Python and the packages of the recipe, installed at exactly pinned versions,
- optionally, clones of git repositories at pinned commits (for reference implementations that are not packages, like COMREF),
- optionally, a **driver script**, which gives the reference implementation the command line Musibench expects (see [Driver scripts](#driver-scripts)),
- `environment.json`, written last, which records that the environment is complete and what is in it.

The metric module in Musibench knows which environment it needs, and starts the environment's program with `subprocess`. It never imports anything from the environment, and the environment never imports Musibench. They exchange file paths and JSON.


## Recipes

A recipe is a folder in the package, `src/musibench/metrics/environments/{name}/`, shipped as package data. It holds `recipe.toml` and the files to copy into the environment (a driver script, if any). For example, an environment for the CollabScore edit rates computed with `musicdiff` 5.2:

```toml
# src/musibench/metrics/environments/musicdiff-5/recipe.toml
name = "musicdiff-5"
description = "musicdiff 5.2 with the music21 version CollabScore pins"
python = ">=3.10"

# Installed with pip, in this order. Every version is pinned exactly.
requirements = [
    "music21==9.9.1",
    "converter21==4.0.1",
    "musicdiff==5.2",
]

# The program Musibench starts. {python} is the environment's interpreter,
# {env} the environment folder, {source.NAME} the clone of a source below.
command = ["{python}", "{env}/driver.py"]

# Files of the recipe folder copied into the environment.
files = ["driver.py"]
```

And one with a git source and no driver, calling the reference implementation's own scripts:

```toml
name = "comref"
description = "The COMREF converter and evaluator, run through their own scripts"
python = ">=3.12"
requirements = ["apted==1.0.3", "pydot==2.0.0", "sortedcontainers==2.4.0", "tabulate==0.9.0", "tqdm==4.66.3"]

[[sources]]
name = "comref"
url = "https://github.com/CVC-DAG/comref-converter.git"
commit = "9a0d554…"          # the full commit hash
license = "GPL-3.0"

# No single command: the metric module calls these scripts itself.
[scripts]
convert = ["{python}", "{source.comref}/src/convert.py"]
evaluate = ["{python}", "{source.comref}/src/evaluate.py"]
```

The fields:

| Field | Meaning |
| --- | --- |
| `name` | The environment's name, also the name of its recipe folder. Several metrics may use one environment. |
| `description` | One line, shown by `musibench environments`. |
| `python` | The Python versions the environment works with, as a version specifier. |
| `requirements` | Packages installed with pip, each pinned with `==`, or as a git URL with a commit. |
| `sources` | Git repositories cloned at a commit, each with the license of the code, shown to the user before installing. |
| `files` | Files of the recipe folder copied into the environment. |
| `command` | The program a metric starts, for environments with one entry point (usually a driver script). |
| `scripts` | Named programs, for environments with several, used by the metric module by name. |

The recipe is part of the metric's implementation: changing a pinned version, a source commit or the driver may change the values. So a change of a recipe bumps the implementation version of every metric that uses it, like a change of a pinned dependency of Musibench itself (see [Versioning and releases](versioning-and-releases.md#pinned-dependencies)).


## Where environments live

Environments live in the `metric-environments` folder of the workspace, next to `datasets` and `predictions` (see [The workspace](prediction-folder-structure.md#the-workspace)):

```
metric-environments/
├── musicdiff-5-3f9a1c2e/
│   ├── venv/
│   ├── driver.py
│   └── environment.json
└── comref-b71d04aa/
    ├── venv/
    ├── sources/comref/
    └── environment.json
```

Like everything else Musibench uses, they stay in the workspace rather than in the home directory, which on a compute cluster is often small, slow, or not the disk the jobs run from. The folder is git-ignored, like `datasets` and `predictions`. An environment is large (about 300 MB with music21), so to share environments between several workspaces, make `metric-environments` a symlink to one folder, the same way as `datasets`. A virtual environment cannot be moved after it is created, but it can be reached through a symlink, because it is always used at the path it was created at.

The folder name is the recipe name and the first 8 characters of a hash of the recipe folder's contents. So a Musibench version with a changed recipe creates a new environment rather than changing an existing one, and two Musibench versions installed side by side do not break each other's environments. Environments that no recipe of the installed Musibench uses any longer are listed by `musibench environments` and removed by `musibench environments prune`.


## Creating an environment

Environments are created **explicitly**, never in the middle of an evaluation, because creating one downloads hundreds of megabytes and may clone code under another license:

```bash
musibench environments                     # list the environments, their state and size
musibench environments install musicdiff-5 # create one
musibench environments install --all       # create all that the installed metrics use
musibench environments remove musicdiff-5
musibench environments prune               # remove environments no recipe uses
```

`install` shows the licenses of the sources before cloning them, then:

1. Finds a Python interpreter that satisfies `python`: the one running Musibench if it fits, else `python3.X` on the `PATH`, newest first. `--python PATH` chooses one explicitly.
2. Creates the folder and a virtual environment in `venv/` with that interpreter (`python -m venv`).
3. Upgrades pip in it and installs `requirements` in one `pip install` call.
4. Clones each source into `sources/{name}/` and checks out its commit.
5. Copies `files`.
6. Runs the environment's self-check, if the recipe has a driver: the driver's `--self-check` must exit with 0 (see below).
7. Writes `environment.json`: the recipe hash, the Python version, the output of `pip freeze`, the commits of the sources, and the time it was created.

`environment.json` is written last. A folder without it is an interrupted installation: it is not used, and `install` deletes it and starts over. A virtual environment cannot be moved after it is created, so the folder is built where it will stay, and this file is what marks it complete.

Musibench records what is installed in an environment (the `pip freeze` and the source commits of `environment.json`) in the `dependencies` of every [`binding.json`](prediction-folder-structure.md#bindingjson) computed with it.


## Using an environment

When a metric that needs an environment is chosen and its environment is not installed:

- If the metric was chosen **by default** (`musibench evaluate` without `--metric`), it is left out, and Musibench prints a warning with the command that installs the environment. The other metrics are computed.
- If it was named with **`--metric`**, the evaluation stops before computing anything, with the same command in the message.

`musibench metrics` shows the environment of every metric and whether it is installed.

A metric that uses an environment implements the same [metric protocol](architecture.md#the-metric-protocol) as any other. Only its `evaluate_sample` differs: instead of calling a library, it sends the sample to the environment's program. So everything else (bindings, failures, aggregation, the report) works the same way for it.


## Driver scripts

A driver script gives a reference implementation the command line Musibench expects, when the reference implementation does not have one that fits (COMREF's `evaluate.py`, for example, writes only ratios, not the sums Musibench aggregates). It runs inside the environment, imports the reference implementation, and speaks the driver protocol below.

**A driver script is part of the program it imports.** It may be shipped in Musibench's recipe folder only if its license allows that: when everything it imports is under a license compatible with Apache-2.0 (MIT, BSD, Apache-2.0), the driver is Apache-2.0 like the rest of Musibench. A driver that imports GPL code must be GPL itself. It then lives outside the Musibench package, in its own repository under its own license, and the recipe lists that repository as a source, the same way as the reference implementation. Musibench's package then contains only the recipe (a name, a URL and a commit), and talks to the driver through its command line and JSON. This keeps the two programs separate, which is the usual reading of the GPL for programs that communicate this way. If in doubt, ask the authors of the reference implementation, which is what we would do anyway.

**The driver protocol.** The driver is started once and evaluates many samples, so that it imports its libraries once (music21 alone takes about 0.3 s to import). It reads one JSON object per line on its standard input and writes one JSON object per line on its standard output, in the same order:

```
→ {"gold": "/…/Staves/3/transcription.musicxml", "predicted": "/…/pages/…/Staves/3/transcription.musicxml"}
← {"state": {"notes": {"operations": 7, "gold": 81}, "...": "..."}, "diagnostics": {"operations": ["..."]}}

→ {"gold": "/…/Staves/4/transcription.musicxml", "predicted": null}
← {"state": {"notes": {"operations": 81, "gold": 81}, "...": "..."}, "diagnostics": null}

→ {"gold": "/…/Staves/7/transcription.musicxml", "predicted": "/…/Staves/7/transcription.musicxml"}
← {"error": "prediction_unreadable", "message": "XML syntax error: mismatched tag <measure> at line 412"}
```

- A request names the gold file and the predicted file (`null` when it is missing, and the driver answers with the state of an empty prediction).
- A response is either `state` and `diagnostics`, exactly as `evaluate_sample` of the [Metrics API](metrics-api.md#the-accumulator-interface) returns them, or an `error`: `prediction_unreadable` or `gold_unusable`, with a `message`. These are turned into the `PredictionUnreadable` and `GoldUnusable` exceptions of the [metric protocol](architecture.md#the-metric-protocol).
- Anything else (a crash, a line that is not JSON, the driver exiting) is a bug in the driver, and stops the evaluation with the driver's error output, like an exception in a metric inside Musibench.
- The driver writes nothing else to its standard output; logs go to the standard error.
- `driver.py --self-check` evaluates a sample bundled with the driver and exits with 0 if the result is what it should be. `install` runs it.

Each evaluation worker process starts its own driver the first time it evaluates a sample of the metric, and keeps it until the evaluation ends. So with `--jobs 8`, eight drivers run side by side, each with its own imports.

Without a driver (as with COMREF's own scripts), the metric module calls the reference implementation's scripts directly, once per sample, with temporary files. This is simpler but slower, because every call starts Python and imports the libraries again.


## In the code

| Module | What it does |
| --- | --- |
| `metrics/environments/{name}/` | The recipes, as package data. The wheel check in CI lists them. |
| `metrics/environment.py` | Reading recipes, locating environments, `environment.json`, creating and removing environments. |
| `metrics/driver.py` | `DriverProcess`: starting a driver, sending requests and reading responses. A driver that dies is not restarted: it is a bug. |
| `cli/environments_command.py` | `musibench environments` and its subcommands. |

A metric declares its environment as a class attribute (`ENVIRONMENT = "musicdiff-5"`, or `None` for metrics that run in Musibench's own environment), so the registry can report it without importing anything.

**Tests.** A test recipe with no requirements and a small driver, under `tests/`, is installed into a temporary folder, without network access: it creates a virtual environment, copies the driver, runs its self-check, and evaluates a few requests, including both errors and a crash. Recipes with real requirements are not installed in CI, except as part of the reference test of their metric.

**When to build it.** Not before a metric needs it. The first one will (the mAP metrics, MTN brought back, or exact CollabScore numbers), and the step that adds that metric adds this machinery with it.
