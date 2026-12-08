# Rough edges

Known simplifications and gaps in the current design. They are deliberately deferred so we can get a prototype running quickly, and will be cleaned up as we reach the relevant parts of the codebase. This page exists so we don't forget them.


## v2 Features

- **There is no "score" subdivision level** — Musicorpus spec 1.0 does not define it either, but some datasets do have it (the [CollabScore dataset](https://github.com/collabscore/dataset)). Somewhere in the future, re-define Musicorpus to version 2.0 and include the score level. Then re-design Musibench to support it, again, version 2.0. Right now, the page-level is sufficient for OMR model evaluation, and pages are aggregated per score by their `metadata.json` (see *SampleGroup* in [Domain model](domain-model.md)).

- **There are no measure subdivision levels** — `layout.json` annotates staff, grandstaff and system measures, but Musicorpus 1.0 has no measure-level sample folders. CollabScore provides images of what would be system measures. These levels should first be added to Musicorpus (say 1.1) and only then to Musibench. No known model needs them yet, so this waits for demand. The design keeps the *SubdivisionLevel* open so that adding them is not a redesign.

- **Grouping samples by page metadata** — aggregating metrics per `clarity`, `production`, `notation_complexity` etc. from `metadata.json` (the Musicorpus specification explicitly intends `clarity` for this). Few datasets provide it (OmniOMR, Dolores), so it is a nice-to-have. Grouping by score (`title_description` and `author`) already exists, so this is another group of the same kind, not a redesign.

- **Comparisons of predictions** — a `musibench compare` command putting two or more compatible evaluations side by side (same dataset major version, split, level, metric bindings and metric versions): a table of split-level values, and the per-sample differences between models (where model A beats model B the most), possibly with statistical tests (e.g. paired bootstrap over aligned samples). Dropped from v1 to keep the scope small: for now, open the two reports side by side. Nothing in v1 prevents adding it: it would only read the `metrics/` folders of existing evaluations.


- **MTN metrics** — documented on [their page](metrics/mtn.md), but shelved: the reference implementation is GPL-3.0 and its command line does not output the per-sample sums Musibench aggregates. The page says what it takes to bring them back (an upstream option for those sums, and running COMREF as a [metric environment](metric-environments.md)).


## Known caveats

- **LMX version drift** — *SER for LMX* linearizes gold MusicXML with the LMX version pinned in the metric. If a model was trained with a different LMX version, the values are meaningless. LMX is stable today; revisit if that changes.

- **Timing is environment-dependent** — the *time* metric is only comparable between predictions produced on the same hardware. For Musibot, it also includes network and queuing overhead.
