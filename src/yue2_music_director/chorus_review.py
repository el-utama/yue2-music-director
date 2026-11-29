"""Pair-scoped editorial approval for repeated native vocal choruses."""
from collections import Counter
import re

from .music import native_section
from .prosody import parse_lyrics

PREFIX = "identical_repeated_chorus:"


def candidate_pairs(lyrics):
    counts = Counter()
    chorus = []
    for group in parse_lyrics(lyrics):
        name = native_section(group["name"])
        counts[name] += 1
        if name == "chorus":
            sung = any(not (line.startswith("(") and line.endswith(")"))
                       for line in group["lines"])
            chorus.append((f"chorus#{counts[name]}", sung))
    return [[a, b] for (a, a_sung), (b, b_sung) in zip(chorus, chorus[1:])
            if a_sung and b_sung]


def scoped_key(pair):
    if not isinstance(pair, list) or len(pair) != 2:
        raise ValueError("Expected a chorus occurrence pair")
    if any(not isinstance(x, str) or not re.fullmatch(r"chorus#[1-9][0-9]{0,2}", x)
           for x in pair):
        raise ValueError("Invalid chorus occurrence")
    if int(pair[1].split("#")[1]) != int(pair[0].split("#")[1]) + 1:
        raise ValueError("Chorus occurrences must be successive")
    return PREFIX + ":".join(pair)


def is_scoped_key(key):
    if not isinstance(key, str) or not key.startswith(PREFIX):
        return False
    try:
        return scoped_key(key[len(PREFIX):].split(":")) == key
    except ValueError:
        return False


def approval_flags(review, lyrics):
    """No approval inferred from repeated text or a generic retain decision."""
    rows = review.get("chorus_repeats", [])
    if not isinstance(rows, list) or len(rows) > 23:
        raise ValueError("Invalid chorus repetition approvals")
    eligible = candidate_pairs(lyrics)
    flags = {}
    for row in rows:
        if not isinstance(row, dict) or set(row) != {"sections", "rationale"}:
            raise ValueError("Invalid chorus repetition decision")
        pair, reason = row["sections"], row["rationale"]
        key = scoped_key(pair)
        if (pair not in eligible or key in flags or not isinstance(reason, str)
                or not reason.strip() or len(reason) > 1000):
            raise ValueError("Unmatched, duplicate or unjustified chorus approval")
        flags[key] = reason
    if flags and review.get("decision") != "retain":
        raise ValueError("Stopped editorial review cannot approve chorus repetition")
    return flags
