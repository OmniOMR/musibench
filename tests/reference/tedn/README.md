# TEDn reference

Pairs of gold and predicted scores, and the costs that the code of [OLiMPiC](https://github.com/ufal/olimpic-icdar24), the reference implementation of [TEDn](../../../docs/metrics/tedn.md), computes on them. `tests/test_reference_tedn.py` checks that Musibench computes the same costs, exactly.

The gold scores are made up by `make_tedn_scores.py`, with the helpers of the [SER for LMX reference](../ser-lmx/README.md), so they are licensed with the rest of Musibench. Each prediction is written twice: as LMX, which OLiMPiC's `TEDn_lmx_xml` takes, and as the MusicXML that the `lmx` Decoder makes of it, which Musibench takes, as Zeus writes its MusicXML output. So the test also checks the claim of the metric page that the two agree. Each pair targets one thing: edits, tuplets, a prediction longer than the gold, a grandstaff and a grandstaff predicted as one staff, dynamics (counted by the full flavor, not encoded by LMX), a gold with two parts (refused), and predictions Musibench cannot compare (not XML, two parts), which OLiMPiC is given as empty LMX, its empty part.

`expected.json` was produced with the reference code by:

```bash
git clone https://github.com/ufal/olimpic-icdar24 /tmp/olimpic && git -C /tmp/olimpic checkout f4f45ac
.venv/bin/python tests/reference/tedn/make_tedn_scores.py
.venv/bin/python tests/reference/tedn/compute_tedn_reference.py /tmp/olimpic
```

The size limit of Musibench's TEDn is not part of the reference; a separate test checks it.
