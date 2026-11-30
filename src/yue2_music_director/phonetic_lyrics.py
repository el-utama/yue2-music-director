"""Offline US English dictionary evidence. No guessed pronunciation or sung alignment."""
from collections import Counter
import hashlib
from itertools import combinations
from pathlib import Path
import re
import unicodedata

from .prosody import parse_lyrics
from .music import native_section

SCHEMA="english-phonetic-lyrics-v1"
REVISION="74790861f652b15e4ac49015a90074ad62a27690"
DICT_SHA="2c0411740cce3e2026a80b90b650d5f6a7258164"
LICENSE_SHA="81a0ae8ec00962d2ccce9f93c1dcb17d3cb57abb"
VOWELS=set("AA AE AH AO AW AY EH ER EY IH IY OW OY UH UW".split())
CONSONANTS=set("B CH D DH F G HH JH K L M N NG P R S SH T TH V W Y Z ZH".split())
TOKEN=re.compile(r"[\w]+(?:['-][\w]+)*",re.UNICODE)
ENTRY=re.compile(r"([-.'a-z0-9]+)(?:\(([1-9][0-9]*)\))?")


def _blob(path, expected, limit):
    path=Path(path)
    if path.stat().st_size>limit:
        raise ValueError("Oversized pronunciation source")
    raw=path.read_bytes()
    sha=hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\0"+raw).hexdigest()
    if sha!=expected:
        raise ValueError("Pronunciation source checksum mismatch: "+path.name)
    return raw


def load(directory):
    directory=Path(directory)
    raw=_blob(directory/"cmudict.dict",DICT_SHA,4_000_000)
    _blob(directory/"LICENSE",LICENSE_SHA,10_000)
    entries={}
    for line in raw.decode("ascii").splitlines():
        if not line.strip():
            continue
        spelling,*phones=line.split(" #",1)[0].split()
        match=ENTRY.fullmatch(spelling)
        if not match or not phones or any(
                p not in CONSONANTS and not (p[:-1] in VOWELS and p[-1:] in ("0","1","2"))
                for p in phones):
            raise ValueError("Unsupported pinned dictionary entry")
        word=match.group(1)
        entries.setdefault(word,[]).append(tuple(phones))
    return {word:tuple(dict.fromkeys(variants)) for word,variants in entries.items()}


def _variant(phones):
    stress="".join(p[-1] for p in phones if p[-1:] in ("0","1","2"))
    # CMUdict contains a few vowelless interjections. Do not claim zero
    # sung syllables or infer an unstated vowel.
    indices=[i for i,p in enumerate(phones) if p[-1:] in ("1","2")]
    tail=None
    if indices:
        tail=" ".join(p[:-1] if p[-1:] in ("0","1","2") else p for p in phones[indices[-1]:])
    return {"phones":list(phones),"syllables":len(stress) if stress else None,
            "lexical_stress":stress or None,"rhyme_tail":tail}


def word_evidence(word, lexicon):
    variants=[_variant(p) for p in lexicon.get(word,())]
    counts=[v["syllables"] for v in variants]
    return {"word":word,"status":"known" if variants else "unknown",
            "variants":variants,
            "syllable_range":[min(counts),max(counts)] if counts and None not in counts else None}


def rhyme(a,b):
    if a["word"]==b["word"]:
        return "same_word"
    x={v["rhyme_tail"] for v in a["variants"]}
    y={v["rhyme_tail"] for v in b["variants"]}
    if not x or not y or None in x or None in y:
        return "unknown"
    if not x&y:
        return "no_exact_tail_match"
    if len(x)==len(y)==1:
        return "all_variants_match"
    return "variant_dependent_match"


def _tokens(text):
    text=unicodedata.normalize("NFKC",text).casefold().replace("’","'")
    # Preserve leading apostrophes in elisions rather than silently expanding
    # them; digits/unknown spellings stay unknown.
    return re.findall(r"'?[\w]+(?:['-][\w]+)*",text,re.UNICODE)


def analyze(lyrics, language, lexicon):
    if len(lyrics)>20000:
        raise ValueError("Lyric input exceeds size limit")
    base={"schema":SCHEMA,"language":language,
          "lyrics_sha256":hashlib.sha256(lyrics.encode()).hexdigest(),
          "dictionary_revision":REVISION,"dictionary_blob_sha":DICT_SHA,
          "artistic_acceptance":False,"musical_stress_assessed":False,
          "sung_phonemes_assessed":False,"word_note_alignment_assessed":False}
    if language!="en":
        return {**base,"status":"unsupported_language","sections":[]}
    groups=parse_lyrics(lyrics)
    if len(groups)>24 or sum(len(g["lines"]) for g in groups)>120:
        raise ValueError("Lyric section/line limit")
    occurrences=Counter()
    sections=[]
    known=unknown=ambiguous=0
    for g in groups:
        name=native_section(g["name"])
        occurrences[name]+=1
        lines=[]
        for i,line in enumerate(g["lines"],1):
            if line.startswith("(") and line.endswith(")"):
                continue
            tokens=_tokens(line)
            if not tokens:
                continue
            if len(tokens)>80:
                raise ValueError("Lyric line token limit")
            words=[word_evidence(w,lexicon) for w in tokens]
            known+=sum(w["status"]=="known" for w in words)
            unknown+=sum(w["status"]=="unknown" for w in words)
            ambiguous+=sum(len(w["variants"])>1 for w in words)
            ranges=[w["syllable_range"] for w in words]
            bounds=[sum(r[j] for r in ranges) for j in (0,1)] if all(r is not None for r in ranges) else None
            lines.append({"line":i,"words":words,"syllable_range":bounds})
        pairs=[]
        for a,b in combinations(lines,2):
            pairs.append({"first":a["line"],"second":b["line"],
                          "status":rhyme(a["words"][-1],b["words"][-1])})
        sections.append({"section":f"{name}#{occurrences[name]}","lines":lines,"end_rhyme_pairs":pairs})
    return {**base,"status":"dictionary_evidence","sections":sections,
            "coverage":{"known_tokens":known,"unknown_tokens":unknown,"multi_variant_tokens":ambiguous},
            "limits":["US English dictionary variants, not context-selected pronunciation.",
                      "Tail equality ignores stress digits after selecting last stressed vowel; not a full rhyme-quality judgment.",
                      "Same spelling is reported separately, not scored as rhyme.",
                      "Line syllable bounds sum independent word variants; no connected-speech, meter or singing inference.",
                      "Standalone parenthetical cues excluded; inline cues may be tokenized. Unknown words are never guessed."]}
