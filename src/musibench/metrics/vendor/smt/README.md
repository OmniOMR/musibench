# SMT kern tokenization

From the [Sheet Music Transformer](https://github.com/antoniorv6/SMT) by Antonio Ríos-Vila, at commit `20d8240`, under the MIT license (`LICENSE` in this folder).

`kern.py` holds, copied unchanged:

- `clean_kern` and `parse_kern` from `utils.py`: how SMT cleans and splits its \*\*kern gold;
- `parse_krn_content` from `eval_functions.py`: how SMT tokenizes \*\*kern text for SER.

Only the imports these functions need are kept. `musibench/metrics/ser.py` adapts them to the metric protocol, as [SER](../../../../../docs/metrics/ser.md#ser-kern) describes. The code is excluded from ruff and from mypy's annotation requirement, so that it stays identical to the original.
