"""Header: what was evaluated, enough to identify the prediction without other files."""

from ...prediction.check import plural
from ...prediction.manifest import CliRunner, MusibotRunner, PredictionManifest
from ..data import ReportData
from ..html import Html, el

NORMALIZATION_PAGE = (
    "https://github.com/OmniOMR/musibench/blob/main/docs/invisible-header-normalization.md"
)


def render(data: ReportData) -> Html:
    manifest = data.manifest
    selection = data.check.selection
    pages = {sample.id.page for sample in selection.samples}
    evaluated = data.evaluated_at()
    rows: list[tuple[str, object]] = [
        ("model", manifest.model_name),
        ("runner", describe_runner(manifest)),
        ("dataset", f"{manifest.dataset_name} {manifest.dataset_version}"),
        ("splits file", manifest.splits_file),
        ("split", manifest.split),
        ("level", manifest.subdivision_level.value),
        ("input files", ", ".join(manifest.input_files)),
        ("output files", ", ".join(manifest.output_files)),
        ("samples", f"{len(selection.samples)} on {plural(len(pages), 'page')}"),
        ("predicted", manifest.created_at.strftime("%Y-%m-%d %H:%M:%S UTC")),
        ("evaluated", evaluated.strftime("%Y-%m-%d %H:%M:%S UTC") if evaluated else "not yet"),
        ("musibench", data.check.manifest.musibench_version),
        ("prediction", relative(data)),
    ]
    if data.header is not None:
        rows.append(("header normalization", normalization(data)))

    return el(
        "header",
        el("h1", f"{manifest.model_name} on {manifest.dataset_name}"),
        el("dl", [(el("dt", name), el("dd", value)) for name, value in rows], class_="header"),
    )


def describe_runner(manifest: PredictionManifest) -> str:
    runner = manifest.runner
    if isinstance(runner, CliRunner):
        return f"cli ({' '.join(runner.command)}, batch size {runner.batch_size})"
    if isinstance(runner, MusibotRunner):
        return f"musibot ({runner.pipeline_name} {runner.pipeline_version}, {runner.musibot_url})"
    return "external (the manifest was written by hand)"


def relative(data: ReportData) -> str:
    try:
        return str(data.folder.path.resolve().relative_to(data.workspace.root.resolve()))
    except ValueError:
        return str(data.folder.path)


def normalization(data: ReportData) -> Html:
    assert data.header is not None
    values = data.header.split["values"]
    kinds = ", ".join(
        f"{kind} {int(values[kind])}" for kind in ("clef", "key", "time") if values[kind]
    )
    text = (
        f"{int(values['normalized'])} of {data.header.split['samples']} predicted "
        f"{data.header.record.predicted_file} files rewritten to the gold's invisible header"
    )
    if kinds:
        text += f" ({kinds})"
    if values["refused"]:
        text += f", {int(values['refused'])} could not be normalized"
    return el("span", text, " — ", el("a", "how and why", href=NORMALIZATION_PAGE))
