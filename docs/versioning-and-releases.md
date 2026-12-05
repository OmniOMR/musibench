# Versioning and releases

Musibench is one package in one repository, so a release is one git tag and there is one package version, like [Zeus](https://github.com/OmniOMR/zeus/blob/main/docs/versioning-and-releases.md). The important part is the same as in Zeus and [Musicorpus](https://github.com/OmniOMR/musicorpus/blob/main/docs/versioning-and-releases.md): **the version is not written down.** It is derived from the git tags at build time.


## The version comes from the tags

`pyproject.toml` declares the version *dynamic* and lets [hatch-vcs](https://github.com/ofek/hatch-vcs) derive it:

```toml
[build-system]
requires = ["hatchling", "hatch-vcs"]

[project]
name = "musibench"
dynamic = ["version"]

[tool.hatch.version]
source = "vcs"
```

That is the whole configuration. Musibench is at the repository root and has only its own tags, and setuptools-scm strips a leading `v` by itself.

What you get out:

| Where you are | Version built |
| --- | --- |
| Exactly on `v0.1.0`, clean tree | `0.1.0` |
| 3 commits after it | `0.1.1.dev3+g2d478f1` |
| 3 commits after it, with uncommitted edits | `0.1.1.dev3+g2d478f1.d20261205` |
| Before the first tag | `0.1.dev15+g6886d53` |

The `.dev` number counts commits since the tag, so it rises monotonically and every commit gets a distinct, correctly-ordered version. The `0.1.1` part is a *guess*: setuptools-scm assumes the next release bumps the patch. Only the ordering matters.

A dirty working tree counts as being past the tag, so building a release from a tree with uncommitted changes cannot silently produce a release version.


### Why not just write the version down

Because `pip` decides whether to reinstall by comparing **version strings, and nothing else**. It records the commit it installed from in `direct_url.json` and then ignores it when making that decision. With a hand-maintained version that stays `0.1.0` across a development cycle:

| Situation | What pip does |
| --- | --- |
| Same version, new commit, plain install | **nothing, silently** |
| Same version, new commit, `pip install -U` | **nothing, silently**: `-U` does not help |
| Different version, plain install | installs it, no `-U` needed |
| `--force-reinstall --no-deps` | always reinstalls |

The first two rows are the trap, and Musibench is installed from a git URL, which is exactly where it bites: a colleague reinstalls from a newer commit, pip prints nothing alarming, and they keep evaluating with the old code.


## Three numbers that are easy to confuse

| Number | What it versions | Where it lives |
| --- | --- | --- |
| **The package version** | The code: the CLI, the formats it writes. Semver, derived from the tags as above. | Nowhere: computed at build time from `git describe`. Recorded as `musibench_version` in every `prediction.json` and `binding.json` (see [Prediction folder structure](prediction-folder-structure.md)). |
| **A metric's implementation version** | What one metric computes. Bumped whenever its values may change, including a new version of a library it depends on. | Declared by the metric (see [Metrics API](metrics-api.md)), recorded as `metric_version` in [`binding.json`](prediction-folder-structure.md#bindingjson). |
| **A dataset's version** | The gold data. | `dataset_version` in the dataset's `musicorpus.json`, recorded in `prediction.json`. |

They are independent on purpose. Whether two results can be compared is decided by the metric versions and the dataset version, not by the package version: a release that only adds a command, or fixes a report, leaves every metric version as it was, and earlier results stay comparable with new ones.


## Pinned dependencies

Dependencies that change computed values are pinned exactly in `pyproject.toml`, because they are part of the metrics' implementation versions: `musicdiff` (OMR-NED, CollabScore edit rates), `linearized-musicxml` (SER for LMX), `zss` (TEDn) and `apted` (MTN). Raising one of them is a change of the metrics that use it: bump their implementation versions in the same commit, and say so in the changelog.

Four dependencies are git URLs rather than PyPI releases: `musicorpus`, `musibot-client` and `musibot-core`, and `linearized-musicxml` (lmx), whose PyPI release is older than the version Zeus models were trained with. Musibot's client names `musibot-core` without saying where it comes from, so Musibench sources both, at matching releases. Git URLs are what keeps Musibench off PyPI, which rejects them.


## Installing a released version

```bash
pip install 'musibench @ git+https://github.com/OmniOMR/musibench.git@v0.1.0'
```

To follow development rather than a release, put a branch name or a commit SHA where the tag goes. Because each commit builds a distinct version, a plain `pip install` of a newer commit replaces what is there, with no `--force-reinstall` needed.

Musibench requires **python 3.12** or newer, because `musicdiff` 6.0 does.


## Cutting a release

Say Musibench is going to `0.1.0`.

1. Move `CHANGELOG.md` entries from *Unreleased* into a `## 0.1.0 — 2026-12-31` section.
2. Commit that, and anything else the release needs. There is **no version to bump**: that is the point of deriving it.
3. Tag and push:

   ```bash
   git tag v0.1.0
   git push origin main v0.1.0
   ```

4. Create the release page, with that changelog section as its notes:

   ```bash
   gh release create v0.1.0 --title "Musibench 0.1.0" --notes-file notes.md
   ```

5. Attach the PDF reports of the well-known models that this release publishes, as release assets (see [Report structure](report-structure.md#file-format)).

6. Sanity-check that the tag builds clean, with no `.dev` suffix:

   ```bash
   pip download --no-deps -d /tmp/check \
     'musibench @ git+https://github.com/OmniOMR/musibench.git@v0.1.0'
   ```

Tags for the code are `v`-prefixed. Nothing else may be.


## When the build needs git

The version is computed at build time by running `git`, so the build needs a repository:

- **A source archive has no history.** GitHub's "Download ZIP", `git archive`, or a `COPY` into a Docker image that excludes `.git` all fail to build with `unable to detect version`. Installing from a `git+https://` link is fine: pip clones, so the history is there.
- **It needs the tags, not just the history.** A normal `git clone` fetches them; a shallow or `--no-tags` clone, typical in CI, does not. This is why the workflow checks out with `fetch-depth: 0`. `git fetch --tags` fixes a local clone.
- **The escape hatch is `SETUPTOOLS_SCM_PRETEND_VERSION`**, which forces a version when there is no repository to read. The more precise `SETUPTOOLS_SCM_PRETEND_VERSION_FOR_<NAME>` form does *not* work under hatch-vcs, which does not pass the distribution name through; use the plain variable.
- **The `+g<sha>` local segment cannot be uploaded to PyPI.** It never appears on a tagged commit, so it is not a problem today, but it is one of the things to settle before publishing to an index. The other is the git-URL dependencies above.


## The changelog

[CHANGELOG.md](../CHANGELOG.md) is in [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) form: an *Unreleased* section at the top that accumulates entries as work lands, and one section per released version below it. It is the source text for the GitHub release notes, and it is the only human-written record of what a version contains: the tag says when, the changelog says what.

Entries are written for whoever installs Musibench, so they describe behaviour and contracts rather than commits. A change of a metric's implementation version always gets an entry, because it decides which earlier results the new ones can be compared with.
