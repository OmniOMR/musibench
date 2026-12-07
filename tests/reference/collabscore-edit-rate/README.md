# CollabScore edit rates reference

Pairs of gold and predicted scores, and what the code of the [CollabScore repository](https://github.com/collabscore/dataset), the reference implementation of the [CollabScore edit rates](../../../docs/metrics/collabscore.md), counts on them. `tests/test_reference_collabscore.py` checks that Musibench counts the same operations and gold objects, and gets the same rates, exactly.

The scores are made up by `make_collabscore_scores.py`, with the helpers of the [OMR-NED reference](../omr-ned/README.md), so they are licensed with the rest of Musibench. Each pair targets one rule of the metric page: a wrong pitch (two operations), a wrong accidental (one), a wrong duration, a chord, a missing measure (not counted), more predicted notes than gold ones (over 100 %), a wrong clef (counted), key and time signature (not counted), edited lyrics, lyrics invented where the gold has none, a piano staff, a prediction that is not XML, and gold in MEI and \*\*kern.

`expected.json` was produced with the reference code by:

```bash
git clone https://github.com/collabscore/dataset /tmp/collabscore
git -C /tmp/collabscore checkout f6f2330
.venv/bin/python tests/reference/collabscore-edit-rate/make_collabscore_scores.py
.venv/bin/python tests/reference/collabscore-edit-rate/compute_collabscore_reference.py /tmp/collabscore
```

The CollabScore code is not copied here (it is CC BY-NC-SA 4.0): the script imports `diff_classes.py` from the checkout. It runs each pair as `compare_single_score` of `csd_utils.py` does, at the detail level of the published results, with two differences explained in the script: the operations of `musicdiff` 6.0 are passed to `MdiffOp` by their fields, and a pair whose prediction cannot be parsed, which CollabScore skips, records only the gold objects.
