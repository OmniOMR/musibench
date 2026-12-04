# Rough edges

Known simplifications and gaps in the current design. They are deliberately deferred so we can get a prototype running quickly, and will be cleaned up as we reach the relevant parts of the codebase. This page exists so we don't forget them.


## v2 Features

- **There is no "score" subdivision level** — Musicorpus spec 1.0 does not define it either, but some datasets do have it (the [CollabScore dataset](https://github.com/collabscore/dataset)). Somewhere in the future, re-define Musicorpus to version 2.0 and include the score level. Then re-design Musibench to support it, again, version 2.0. Right now, the page-level is sufficient for OMR model evaluation.


## Deferred items

- **User documentation is missing python version specification** — there's a TODO that needs resolving. Once we know which minimal Python version we can rely on based on our dependencies, we need to put it in.