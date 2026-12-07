# OLiMPiC TEDn

From [OLiMPiC](https://github.com/ufal/olimpic-icdar24) by Jiří Mayer, Milan Straka, Jan Hajič jr. and Pavel Pecina, at commit `f4f45ac`, under the MIT license (`LICENSE.txt` in this folder).

Copied unchanged:

- `TEDn.py` from `app/evaluation/TEDn.py`: the TEDn tree edit distance, with note flattening and its costs, itself based on [`omreval`](https://github.com/ufal/omreval) `treedist_eval.py`, with the corrections listed at its top;
- `actual_durations_to_fractional.py` from `app/symbolic/actual_durations_to_fractional.py`: `<duration>` values as fractions of a quarter note.

`musibench/metrics/tedn.py` prepares the two parts as OLiMPiC's `app/evaluation/TEDn_lmx_xml.py` does and calls `TEDn`, as [TEDn](../../../../../docs/metrics/tedn.md) describes. The code is excluded from ruff and mypy, so that it stays identical to the original.
