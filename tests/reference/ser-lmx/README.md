# SER for LMX reference

Pairs of gold MusicXML and predicted LMX, and what the code of [Zeus](https://github.com/OmniOMR/zeus) and [OLiMPiC](https://github.com/ufal/olimpic-icdar24), the reference implementations of [SER for LMX](../../../docs/metrics/ser.md#ser-lmx), makes of them. `tests/test_reference_ser_lmx.py` checks that Musibench produces the same gold tokens and the same SER and SER-nt, exactly.

The gold scores are made up by `make_ser_lmx_scores.py`, so they are licensed with the rest of Musibench, and the predictions are the gold's own tokens with deliberate edits. Each pair targets one thing: edits, tuplets (SER-nt), a prediction longer than the gold, an empty prediction, a final line break, an invisible F4 clef and key and an invisible C3 clef that the gold's normalization turns into the LMX placeholder, a model that read the invisible clef instead, a grandstaff, a gold with two parts and a gold with an invisible clef change, which Zeus cannot convert, and a prediction that is not UTF-8.

`expected.json` was produced with the reference code by:

```bash
git clone https://github.com/OmniOMR/zeus /tmp/zeus && git -C /tmp/zeus checkout 02f2579
git clone https://github.com/ufal/olimpic-icdar24 /tmp/olimpic && git -C /tmp/olimpic checkout f4f45ac
.venv/bin/python tests/reference/ser-lmx/make_ser_lmx_scores.py
.venv/bin/python tests/reference/ser-lmx/compute_ser_lmx_reference.py /tmp/zeus /tmp/olimpic
```

The gold LMX of each pair is what Zeus's `convert_musicxml` writes into a Zeus dataset; the values are those of Zeus's `symbol_error_rate`, which the script checks against OLiMPiC's `ser_metric`, per pair and over all pairs.
