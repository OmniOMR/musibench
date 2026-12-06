# Musibench

A benchmarking rig for OMR models on [MusiCorpus](https://github.com/OmniOMR/musicorpus) datasets. The [README](README.md) links the documentation and holds the TODO list. The documentation is written first and is the specification: the code follows it, and a change of behaviour starts with a change of the docs.


## Toolchain

The development environment is `.venv`, created with **python 3.12**, the floor of `requires-python` (set by `musicdiff` 6.0), so that syntax needing something newer fails here rather than in CI. Install with `.venv/bin/pip install -e '.[dev]'`. Everything runs out of it:

```bash
.venv/bin/python -m pytest
.venv/bin/python -m ruff check .
.venv/bin/python -m ruff format --check .
.venv/bin/python -m mypy
```

The formatter owns the layout of the code, including python inside markdown fences in `docs/`. Do not hand-wrap around it.

mypy is not `strict`, but requires annotated function definitions (`disallow_untyped_defs`): the codebase starts from nothing and can be annotated from its first line. The configuration in `pyproject.toml` is the contract; tighten it rather than adding `# type: ignore`.

The version comes from git tags, never from a file; see [docs/versioning-and-releases.md](docs/versioning-and-releases.md).


## Things that are easy to break

**`musibench --help` must stay fast.** Command modules import music21, musicdiff and the other metric libraries inside `execute`, never at module level. `tests/test_cli.py` fails if building the parser imports one of them.

**Libraries that change computed values are pinned exactly** (`musicdiff`, `linearized-musicxml`, `zss`). Raising one is a change of the metrics that use it: bump their implementation versions in the same commit and record it in the changelog. `linearized-musicxml` is also used by the [invisible header normalization](docs/invisible-header-normalization.md#versions), which has its own version.

**Anything an installed package reads must be found relative to `__file__`** (package data, such as the report's assets) **or to the working directory** (the workspace: `datasets/`, `adapters/`, `predictions/`), never relative to the repository root, which does not exist once the package is installed from a git URL. Add package data to the wheel check in `.github/workflows/checks.yml`.


## Markdown conventions

Match the repository's existing markdown style when creating or editing `.md` files:

- Leave exactly one blank line after a heading.
- Leave exactly two blank lines before a heading (unless the heading is the first line of the file).
- Do not hard-wrap paragraphs: write each paragraph as a single line and let the editor soft-wrap it.
