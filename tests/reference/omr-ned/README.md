# OMR-NED reference

Pairs of gold and predicted scores, and the values that [`musicdiff`](https://github.com/gregchapman-dev/musicdiff) 6.0, the reference implementation of [OMR-NED](../../../docs/metrics/omr-ned.md), computes on them. `tests/test_reference_omr_ned.py` checks that Musibench computes the same values, exactly.

The scores are made up by `make_omr_ned_scores.py`, so they are licensed with the rest of Musibench. Each pair targets one thing: a wrong pitch or duration, a missing bar, lyrics, a piano staff, unrelated scores, a prediction that is not XML, a gold that cannot be parsed, a gold that music21 writes as an empty part, a \*\*kern file that converter21 repairs, and gold in MEI and \*\*kern against predicted MusicXML.

`expected.json` was produced with the reference code by:

```bash
.venv/bin/python tests/reference/omr-ned/make_omr_ned_scores.py
.venv/bin/python tests/reference/omr-ned/compute_omr_ned_reference.py
```

For each pair, it holds what `musicdiff._diff_omr_ned_metrics` returns, the function that `musicdiff.diff_ml_training` calls for each pair of files, and for the split, the overall score of `diff_ml_training` itself over the pairs whose files have the same name.
