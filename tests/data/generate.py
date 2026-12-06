"""Generates the fixture dataset in `tests/data/datasets/Musibench.Fixture`.

The output is committed, so the tests do not need this script or Pillow. Run
it again after changing it, from the repository root:

    .venv/bin/python tests/data/generate.py

The dataset is tiny but holds every case the code must handle
(docs/architecture.md#testing):

    page-a      test split; image and MusicXML; Staves 1, 2 and Grandstaves 1
    page-b      test split; image and MusicXML; Staves 1 (complete),
                2 (image, no gold MusicXML), 3 (MusicXML, no image)
    page-c      train split; image and MusicXML; Staves 1
    page-d      test split; image only, and no subdivisions
    page-e      in no split
    page-gone   named by the test split, not on disk

`splits.mini.json` is an alternative splits file whose test split is `page-a`
alone.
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
        <key><fifths>0</fifths></key>
        <time><beats>4</beats><beat-type>4</beat-type></time>
        <clef><sign>G</sign><line>2</line></clef>
      </attributes>
      <note><pitch><step>{step}</step><octave>4</octave></pitch><duration>4</duration><type>whole</type></note>
    </measure>
  </part>
</score-partwise>
"""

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
            step = "CDEFGAB"[index % 7]
            (folder / "transcription.musicxml").write_text(
                MUSICXML.replace("{step}", step), encoding="utf-8"
            )

    print(f"Written {DATASET}")


def write_json(path: Path, data: object) -> None:
    path.write_text(json.dumps(data, indent=4) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
