"""Generates the fixture dataset in `tests/data/datasets/Musibench.Fixture`.

The output is committed, so the tests do not need this script or Pillow. Run
it again after changing it, from the repository root:

    .venv/bin/python tests/data/generate.py

The dataset is tiny but holds every case the code must handle
(docs/architecture.md#testing):

    page-a      test split; image and MusicXML; Staves 1, 2 and Grandstaves 1
    page-b      test split; image and MusicXML; Staves 1 (complete, with an
                invisible F4 clef and key of two sharps, as a staff of a
                manuscript that continues the previous one), 2 (image, no gold
                MusicXML), 3 (MusicXML, no image)
    page-c      train split; image and MusicXML; Staves 1
    page-d      test split; image only, and no subdivisions
    page-e      in no split
    page-gone   named by the test split, not on disk

`splits.mini.json` is an alternative splits file whose test split is `page-a`
alone.

page-a and page-c have a `metadata.json` naming the same score, page-d one
whose title and author do not apply (`false`), and page-b none, so its score
is unknown.
"""

import json
import shutil
from pathlib import Path

from PIL import Image

DATASET = Path(__file__).parent / "datasets" / "Musibench.Fixture"

MANIFEST = {
    "musicorpus_version": "1.0",
    "full_institution_name": "Musibench",
    "short_institution_name": "Musibench",
    "institution_url": "https://github.com/OmniOMR/musibench",
    "full_dataset_name": "Musibench test fixture",
    "short_dataset_name": "Fixture",
    "dataset_url": "https://github.com/OmniOMR/musibench",
    "dataset_version": "1.0",
    "created_at": "2026-12-06T00:00:00Z",
    "author_emails": ["mayer@ufal.mff.cuni.cz"],
}

SPLITS = {
    "train": ["page-c"],
    "validation": [],
    "test": ["page-d", "page-gone", "page-a", "page-b"],
}

MINI_SPLITS = {"train": [], "validation": [], "test": ["page-a"]}

MUSICXML = """<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE score-partwise PUBLIC "-//Recordare//DTD MusicXML 4.0 Partwise//EN"
  "http://www.musicxml.org/dtds/partwise.dtd">
<score-partwise version="4.0">
  <part-list>
    <score-part id="P1"><part-name>Music</part-name></score-part>
  </part-list>
  <part id="P1">
    <measure number="1">
      <attributes>
        <divisions>1</divisions>
{header}
      </attributes>
      <note><pitch>{pitch}</pitch><duration>4</duration><type>whole</type></note>
    </measure>
  </part>
</score-partwise>
"""

HEADER = """        <key><fifths>0</fifths></key>
        <time><beats>4</beats><beat-type>4</beat-type></time>
        <clef><sign>G</sign><line>2</line></clef>"""

INVISIBLE_HEADER = """        <key print-object="no"><fifths>2</fifths></key>
        <time><beats>4</beats><beat-type>4</beat-type></time>
        <clef print-object="no"><sign>F</sign><line>4</line></clef>"""

INVISIBLE_HEADER_SAMPLE = "page-b/Staves/1"
"""Its note is an F sharp 3, written as the key signature says, without an accidental."""

# (sample path relative to the dataset, has image, has MusicXML)
SAMPLES = [
    ("page-a", True, True),
    ("page-a/Staves/1", True, True),
    ("page-a/Staves/2", True, True),
    ("page-a/Grandstaves/1", True, True),
    ("page-b", True, True),
    ("page-b/Staves/1", True, True),
    ("page-b/Staves/2", True, False),
    ("page-b/Staves/3", False, True),
    ("page-c", True, True),
    ("page-c/Staves/1", True, True),
    ("page-d", True, False),
    ("page-e", True, True),
]


SONATA = {"title_description": "Sonata I [G-Dur op. 40 Nr. 1]", "author": "Muzio Clementi"}

# page name -> the fields of its metadata.json
METADATA: dict[str, dict[str, object]] = {
    "page-a": {"file_name": "Musibench.Fixture/page-a/image.jpg", **SONATA},
    "page-c": {"file_name": "Musibench.Fixture/page-c/image.jpg", **SONATA},
    "page-d": {
        "file_name": "Musibench.Fixture/page-d/image.jpg",
        "title_description": False,
        "author": False,
    },
}


def main() -> None:
    if DATASET.exists():
        shutil.rmtree(DATASET)
    DATASET.mkdir(parents=True)

    write_json(DATASET / "musicorpus.json", MANIFEST)
    write_json(DATASET / "splits.json", SPLITS)
    write_json(DATASET / "splits.mini.json", MINI_SPLITS)

    for index, (path, has_image, has_musicxml) in enumerate(SAMPLES):
        folder = DATASET / path
        folder.mkdir(parents=True)
        if has_image:
            # small and grey, a different shade per sample
            Image.new("L", (16, 8), color=64 + 12 * index).save(folder / "image.jpg", quality=50)
        if has_musicxml:
            if path == INVISIBLE_HEADER_SAMPLE:
                header, pitch = INVISIBLE_HEADER, "<step>F</step><alter>1</alter><octave>3</octave>"
            else:
                header, pitch = HEADER, f"<step>{'CDEFGAB'[index % 7]}</step><octave>4</octave>"
            musicxml = MUSICXML.replace("{header}", header).replace("{pitch}", pitch)
            (folder / "transcription.musicxml").write_text(musicxml, encoding="utf-8")

    for page, metadata in METADATA.items():
        write_json(DATASET / page / "metadata.json", metadata)

    print(f"Written {DATASET}")


def write_json(path: Path, data: object) -> None:
    path.write_text(json.dumps(data, indent=4) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
