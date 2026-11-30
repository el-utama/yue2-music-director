"""Opt-in, offline English lexical evidence; not sung phonemes or score policy."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
from dataclasses import dataclass
from pathlib import Path

SOURCE_REVISION = "74790861f652b15e4ac49015a90074ad62a27690"
SOURCE_BLOB = "2c0411740cce3e2026a80b90b650d5f6a7258164"
SOURCE_SIZE = 3618488
SCHEMA = "english-pronunciation-v1"
VOWELS = frozenset("AA AE AH AO AW AY EH ER EY IH IY OW OY UH UW".split())
CONSONANTS = frozenset("B CH D DH F G HH JH K L M N NG P R S SH T TH V W Y Z ZH".split())
PHONES = CONSONANTS | frozenset(v + s for v in VOWELS for s in "012")
KEY = re.compile(r"([-a-z0-9.']+)(?:\(([1-9][0-9]*)\))?", re.ASCII)


@dataclass(frozen=True)
class Variant:
    label: str
    phones: tuple[str, ...]

    @property
    def stress(self):
        return tuple(int(p[-1]) for p in self.phones if p[-1] in "012")

    @property
    def rhyme_tail(self):
        for i in range(len(self.phones) - 1, -1, -1):
            if self.phones[i][-1] in "12":
                return tuple(p.rstrip("012") for p in self.phones[i:])
        return None

    def evidence(self):
        return {"label": self.label, "phones": list(self.phones),
                "syllable_nuclei": len(self.stress), "lexical_stress": list(self.stress),
                "rhyme_tail": list(self.rhyme_tail) if self.rhyme_tail is not None else None}


def _parse(raw: bytes):
    """Internal parser; public loading always checks the pinned byte identity."""
    entries = {}
    seen = set()
    for number, line in enumerate(raw.decode("utf-8").splitlines(), 1):
        body = line.split("#", 1)[0].strip()
        if not body:
            continue
        label, *phones = body.split()
        match = KEY.fullmatch(label)
        if not match or not phones or any(p not in PHONES for p in phones) or label in seen:
            raise ValueError(f"Invalid dictionary entry at line {number}")
        seen.add(label)
        entries.setdefault(match[1], []).append(Variant(label, tuple(phones)))
    if not entries:
        raise ValueError("Empty dictionary")
    return {word: tuple(variants) for word, variants in entries.items()}


def load_dictionary(path: Path):
    """Read at most the pinned byte count plus one; verify Git blob SHA-1."""
    with Path(path).open("rb") as f:
        raw = f.read(SOURCE_SIZE + 1)
    if len(raw) != SOURCE_SIZE:
        raise ValueError("Dictionary byte length does not match pinned source")
    digest = hashlib.sha1(b"blob " + str(len(raw)).encode("ascii") + b"\0" + raw,
                          usedforsecurity=False).hexdigest()
    if digest != SOURCE_BLOB:
        raise ValueError("Dictionary Git blob SHA-1 does not match pinned source")
    return _parse(raw)


def _key(word, language):
    if language != "en":
        return None, "unsupported_language"
    if not isinstance(word, str) or not word.isascii() or not re.fullmatch(r"[-a-zA-Z0-9.']+", word):
        return None, "unsupported_token"
    return word.lower(), None


def lookup(entries, word, *, language):
    key, reason = _key(word, language)
    variants = entries.get(key, ()) if reason is None else ()
    return {"word": word, "language": language,
            "status": "observed" if variants else "unassessable",
            "reason": reason if reason else (None if variants else "unknown_word"),
            "ambiguous_variants": len(variants) > 1,
            "variants": [v.evidence() for v in variants]}


def rhyme(entries, left, right, *, language):
    a, b = lookup(entries, left, language=language), lookup(entries, right, language=language)
    result = {"left": a, "right": b, "status": "unassessable", "reason": None, "pairs": []}
    if a["status"] != "observed" or b["status"] != "observed":
        result["reason"] = "missing_lexical_evidence"
        return result
    if left.lower() == right.lower():
        result.update(status="identical_word", reason="same_normalized_token")
        return result
    for x in entries[left.lower()]:
        for y in entries[right.lower()]:
            if x.rhyme_tail is None or y.rhyme_tail is None:
                outcome = "unassessable"
            elif x.phones == y.phones:
                outcome = "homophone"
            elif x.rhyme_tail == y.rhyme_tail:
                outcome = "tail_match"
            else:
                outcome = "tail_mismatch"
            result["pairs"].append({"left_variant": x.label, "right_variant": y.label,
                                    "outcome": outcome})
    outcomes = {p["outcome"] for p in result["pairs"]}
    if len(outcomes) == 1:
        result["status"] = next(iter(outcomes))
        if result["status"] == "unassessable":
            result["reason"] = "no_stressed_vowel"
    else:
        result.update(status="variant_dependent", reason="pronunciation_not_selected")
    return result


def benchmark(entries):
    """Frozen diagnostic expectations, not independent expert or acoustic labels."""
    cases = [
        ("music_stress", [v["lexical_stress"] for v in lookup(entries, "music", language="en")["variants"]], [[1, 0]]),
        ("above_stress", [v["lexical_stress"] for v in lookup(entries, "above", language="en")["variants"]], [[0, 1]]),
        ("read_variants", len(lookup(entries, "read", language="en")["variants"]), 2),
        ("unknown", lookup(entries, "zzqvnotaword", language="en")["status"], "unassessable"),
        ("unsupported_language", lookup(entries, "music", language="id")["reason"], "unsupported_language"),
    ]
    for left, right, expected in (
        ("night", "light", "tail_match"), ("night", "love", "tail_mismatch"),
        ("read", "red", "variant_dependent"), ("night", "NIGHT", "identical_word"),
        ("blue", "blew", "homophone"), ("shh", "night", "unassessable"),
    ):
        cases.append((left + "/" + right, rhyme(entries, left, right, language="en")["status"], expected))
    rows = [{"case": name, "actual": actual, "expected": expected, "matched": actual == expected}
            for name, actual, expected in cases]
    return {"cases": rows, "matched": sum(r["matched"] for r in rows), "total": len(rows)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dictionary", required=True, type=Path)
    parser.add_argument("--language", required=True, help="Explicit language; only en supported")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--word", action="append")
    group.add_argument("--rhyme", nargs=2)
    group.add_argument("--benchmark", action="store_true")
    args = parser.parse_args()
    if args.benchmark and args.language != "en":
        parser.error("--benchmark requires --language en")
    try:
        entries = load_dictionary(args.dictionary)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    if args.word:
        evidence = [lookup(entries, word, language=args.language) for word in args.word]
    elif args.rhyme:
        evidence = rhyme(entries, *args.rhyme, language=args.language)
    else:
        evidence = benchmark(entries)
    print(json.dumps({"schema": SCHEMA, "source_revision": SOURCE_REVISION,
                      "dictionary_git_blob_sha": SOURCE_BLOB, "language": args.language,
                      "limits": ["English dictionary variants, not contextual pronunciation or singing.",
                                 "Rhyme is a segmental tail diagnostic, not an artistic judgment.",
                                 "No spelling fallback, language detection, lyrics edits or musical stress inference."],
                      "evidence": evidence}, ensure_ascii=True, indent=2))
    return 1 if args.benchmark and evidence["matched"] != evidence["total"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
