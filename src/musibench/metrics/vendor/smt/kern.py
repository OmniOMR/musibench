"""SMT's kern tokenization, copied unchanged (see README.md in this folder).

`clean_kern` and `parse_kern` are from `utils.py`, `parse_krn_content` from
`eval_functions.py`, of https://github.com/antoniorv6/SMT at commit `20d8240`.
Only the imports they need are kept.
"""
# fmt: off

import re
from typing import Literal


def clean_kern(
        krn: str,
        forbidden_tokens: list[str] = ["*staff2", "*staff1", "*Xped", "*tremolo", "*ped", "*Xtuplet", "*tuplet", "*Xtremolo", "*cue", "*Xcue", "*rscale:1/2", "*rscale:1", "*kcancel", "*below"]
        ) -> str:
    forbidden_pattern = "(" + "|".join([t.replace("*", "\\*") for t in forbidden_tokens]) + ")"
    krn = re.sub(f".*{forbidden_pattern}.*\n", "", krn) # Remove lines containing any of the forbidden tokens
    krn = re.sub("(^|(?<=\n))\*(\s\*)*(\n|$)", "", krn) # Remove lines that only contain "*" tokens
    return krn.strip()

def parse_kern(
        krn: str,
        krn_format: Literal["standard"] | Literal["kern"] | Literal["ekern"] | Literal["bekern"] = "bekern" 
        ) -> list[str]:
    krn = clean_kern(krn)
    krn = re.sub("(?<=\=)\d+", "", krn)

    krn = krn.replace(" ", " <s> ")
    krn = krn.replace("\t", " <t> ")
    krn = krn.replace("\n", " <b> ")
    krn = krn.replace(" /", "")
    krn = krn.replace(" \\", "")
    krn = krn.replace("·/", "")
    krn = krn.replace("·\\", "")

    if krn_format == "kern":
        krn = krn.replace("·", "").replace('@', '')
    elif krn_format == "ekern":
        krn = krn.replace("·", " ").replace('@', '')
    elif krn_format == "bekern":
        krn = krn.replace("·", " ").replace("@", " ")

    return krn.strip().split(" ")

def parse_krn_content(krn: str, ler_parsing=False, cer_parsing=False):
    if cer_parsing:
        # krn = krn.replace("\n", " <b> ")
        # krn = krn.replace("\t", " <t> ")
        # tokens = krn.split(" ")
        # characters = []
        # for token in tokens:
            # if token in ['<b>', '<t>']:
                # characters.append(token)
            # else:
                # for char in token:
                    # characters.append(char)
        # return characters
        return list(krn)
    elif ler_parsing:
        krn_lines = krn.split("\n")
        # for i, line in enumerate(krn_lines):
            # line = line.replace("\n", " <b> ")
            # line = line.replace("\t", " <t> ")
            # krn_lines[i] = line
        return krn_lines
    else:
        krn = krn.replace("\n", " <b> ")
        krn = krn.replace("\t", " <t> ")
        return krn.split(" ")
