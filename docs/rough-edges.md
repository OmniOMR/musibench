# Rough edges

Known simplifications and gaps in the current design. They are deliberately deferred so we can get a prototype running quickly, and will be cleaned up as we reach the relevant parts of the codebase. This page exists so we don't forget them.


## v2 Features

- **There is no "score" subdivision level** — Musicorpus spec 1.0 does not define it either, but some datasets do have it (the [CollabScore dataset](https://github.com/collabscore/dataset)). Somewhere in the future, re-define Musicorpus to version 2.0 and include the score level. Then re-design Musibench to support it, again, version 2.0. Right now, the page-level is sufficient for OMR model evaluation.

- **There are no measure subdivision levels** — `layout.json` annotates staff, grandstaff and system measures, but Musicorpus 1.0 has no measure-level sample folders. CollabScore provides images of what would be system measures. These levels should first be added to Musicorpus (say 1.1) and only then to Musibench. No known model needs them yet, so this waits for demand. The design keeps the *SubdivisionLevel* open so that adding them is not a redesign.

- **Grouping samples by page metadata** — aggregating metrics per `clarity`, `production`, `notation_complexity` etc. from `metadata.json` (the Musicorpus specification explicitly intends `clarity` for this). Few datasets provide it (OmniOMR, Dolores), so it is a nice-to-have. *SampleGroup* is generic, so this is a new kind of group, not a redesign.

- **Statistical tests in comparisons** — e.g. paired bootstrap over aligned samples to tell whether a difference between two models is significant. The first version of *Comparison* only shows values and per-sample differences.


## Known caveats

- **LMX version drift** — *SER for LMX* linearizes gold MusicXML with the LMX version pinned in the metric. If a model was trained with a different LMX version, the values are meaningless. LMX is stable today; revisit if that changes.

- **Timing is environment-dependent** — the *time* metric is only comparable between predictions produced on the same hardware. For Musibot, it also includes network and queuing overhead.


## Deferred items

- **User documentation is missing python version specification** — there's a TODO that needs resolving. Once we know which minimal Python version we can rely on based on our dependencies, we need to put it in.

- **`metrics/` and `reports/` folder formats** — sketched in [Prediction folder structure](prediction-folder-structure.md), to be specified once the first metric is implemented.
