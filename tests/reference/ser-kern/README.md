# SER for kern reference

Pairs of gold and predicted \*\*kern files, and what the code of the [Sheet Music Transformer](https://github.com/antoniorv6/SMT), the reference implementation of [SER for kern](../../../docs/metrics/ser.md#ser-kern), makes of them. `tests/test_reference_ser_kern.py` checks that Musibench scores the same tokens and gets the same SER, exactly.

The files are made up by `make_ser_kern_scores.py`, so they are licensed with the rest of Musibench. Each pair targets one step of SMT's cleaning and tokenization: the header, barline numbers and the interpretations `clean_kern` removes, a prediction written in bekern form, a wrong pitch, a missing chord note, a missing line, an extra cell, stem directions after a space, an empty prediction, a single spine (where SMT's removal of four pieces and Musibench's removal of the header line differ) and a prediction that is not UTF-8.

`expected.json` was produced with the reference code by:

```bash
git clone https://github.com/antoniorv6/SMT /tmp/smt && git -C /tmp/smt checkout 20d8240
python3 -m venv /tmp/smt-venv && /tmp/smt-venv/bin/pip install numpy loguru
.venv/bin/python tests/reference/ser-kern/make_ser_kern_scores.py
/tmp/smt-venv/bin/python tests/reference/ser-kern/compute_ser_kern_reference.py /tmp/smt
```

For each file, it records the text SMT scores, after `parse_kern`, the removal of the header line and the decoding of `smt_trainer.py`, and SER from `compute_poliphony_metrics`. The script checks that SMT's own removal of the first four pieces gives the same result on every gold file of two spines.
