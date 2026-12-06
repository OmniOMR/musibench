"""The version of the installed package, derived from the git tags at build time.

See docs/versioning-and-releases.md. It is recorded as `musibench_version` in
every `prediction.json` and `binding.json`.
"""

from importlib.metadata import PackageNotFoundError, version


def package_version() -> str:
    """The installed version, or a placeholder when running from a source tree."""
    try:
        return version("musibench")
    except PackageNotFoundError:
        return "unknown (not installed)"
