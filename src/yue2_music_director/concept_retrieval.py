"""Experimental English lyric concept fallback; no model, network or production integration.

The vocabulary is developer-authored and intentionally limited. It is not an
embedding model, a learned semantic representation or a measure of artistic quality.
"""
from collections import Counter
from contextlib import closing
import json
from pathlib import Path
import re
import sqlite3
import unicodedata

VERSION = "english-concept-fallback-v1"
MAX_WORKS = 1000
MAX_TEXT = 100_000
# General English thematic neighborhoods, not work IDs or query->answer rules.
# Distinct concept groups require distinct evidence. Multiword phrases are
# contiguous token sequences. No inference of negation, narrator or sentiment.
VOCABULARY = {
    "affection": ("love", "affection", "romantic", "beloved", "lover", "sweetheart", "fondness"),
    "concealment": ("secret", "secrecy", "concealed", "concealment", "unspoken", "hidden", "hide", "never told", "silence"),
    "sorrow": ("grief", "sorrow", "sad", "sadness", "anguish", "woes", "despair", "misery", "distress", "heartache"),
    "commitment": ("fidelity", "loyalty", "faithful", "steadfast", "devotion", "dedication", "vow", "heart is fix d", "heart is fixed"),
    "hardship": ("adversity", "hardship", "trouble", "tempest", "tempests", "storm", "storms", "fortune", "fate", "doom", "struggle", "trial"),
    "home": ("home", "house", "cottage", "shelter", "dwelling", "hearth", "abode"),
    "longing": ("nostalgia", "longing", "yearning", "homesick", "homesickness", "exile", "miss", "pine", "return", "reunion"),
    "memory": ("memory", "recollection", "reminiscence", "remember", "remembrance", "memories", "recall", "recalls"),
    "past_time": ("past", "vanished", "bygone", "days gone", "time", "former", "yesterday", "childhood"),
    "sea": ("sea", "ocean", "oceanic", "underwater", "submerged", "waves", "coral", "tides", "maritime", "marine"),
    "treasure": ("treasure", "treasures", "jewels", "riches", "wealth", "pearls", "pearly", "gold"),
    "invitation": ("invitation", "invite", "lure", "beckon", "follow me", "come with me", "lead the way"),
    "mortality": ("death", "dead", "grave", "mortality", "dying", "tomb", "burial", "funeral"),
    "mourning": ("bereavement", "mourning", "mourn", "lament", "tears", "weep", "weeping"),
    "compassion": ("compassion", "pity", "mercy", "sympathy", "kindness", "empathy"),
    "rural_life": ("rural", "village", "pastoral", "countryside", "field", "fields", "meadow", "farm"),
    "clothing": ("apparel", "clothing", "clothes", "dress", "sleeves", "ribands", "ribbons", "lace", "garment"),
    "absence": ("absence", "absent", "separation", "apart", "away", "parting", "farewell"),
    "nature": ("nature", "birds", "tree", "trees", "flowers", "forest", "garden", "woodland"),
    "weather": ("weather", "wind", "winds", "rain", "snow"),
    "light": ("light", "sunshine", "sunbeams", "bright", "radiance", "gleam", "glow"),
    "night": ("night", "dark", "darkness", "evening", "twilight", "midnight", "eve"),
    "peace": ("peace", "calm", "rest", "tranquility", "tranquillity", "quiet", "serenity", "comfort"),
    "journey": ("journey", "travel", "roam", "wander", "road", "path", "voyage", "wandering"),
}


def tokens(text):
    return tuple(re.findall(r"[^\W_]+", unicodedata.normalize("NFKC", text).casefold()))


TERMS = {group: tuple(tokens(term) for term in words) for group, words in VOCABULARY.items()}
MAX_TERM = max(len(term) for words in TERMS.values() for term in words)
# A single exact term must never satisfy two concept neighborhoods.
assert len({term for words in TERMS.values() for term in words}) == sum(map(len, TERMS.values()))


def concepts(text):
    words = tokens(text)
    grams = {words[i:i+n] for n in range(1, MAX_TERM+1) for i in range(len(words)-n+1)}
    return {group for group, terms in TERMS.items() if any(term in grams for term in terms)}


def retrieve(database, query, role, limit=5):
    """Preserve lexical hits; use two-concept evidence only on lexical misses.

    Composer remains lexical because source-backed musical technique labels are
    not available. English-only fallback is explicit and never used by jobs.
    """
    from . import knowledge_bank as kb
    lexical = kb.retrieve(database, query, role, limit)
    if lexical or role != "lyricist":
        return [{**row, "retrieval":{"mode":"lexical"}} for row in lexical]
    requested = concepts(query)
    if len(requested) < 2:
        return []
    uri = Path(database).resolve().as_uri() + "?mode=ro"
    docs = []
    with closing(sqlite3.connect(uri, uri=True)) as db:
        if db.execute("SELECT schema FROM meta").fetchone() != (kb.SCHEMA,):
            raise ValueError("Unsupported knowledge index")
        if db.execute("SELECT count(*) FROM works").fetchone()[0] > MAX_WORKS:
            raise ValueError("Concept pilot corpus exceeds its bounded scan limit")
        for raw_meta, raw_features, lyrics in db.execute(
            "SELECT works.metadata, works.features, search.lyrics FROM works "
            "JOIN search ON works.id=search.id ORDER BY works.id"):
            meta = json.loads(raw_meta)
            if meta["language"] != "en":
                continue
            if not isinstance(lyrics, str) or len(lyrics) > MAX_TEXT:
                raise ValueError("Concept pilot source text exceeds its bounded scan limit")
            observed = concepts(meta["title"] + " " + lyrics)
            docs.append((meta, json.loads(raw_features), observed))
    frequency = Counter(group for _, _, observed in docs for group in observed)
    ranked = []
    for meta, features, observed in docs:
        shared = requested & observed
        # Two distinct semantic neighborhoods, and at least half the query's
        # neighborhoods. This is a conservative heuristic, not entailment.
        if len(shared) < 2 or len(shared)*2 < len(requested):
            continue
        rarity = sum(1/frequency[group] for group in sorted(shared))
        ranked.append((len(shared), rarity, meta["work_id"], {
            "work":meta, "features":features,
            "retrieval":{"mode":VERSION,"shared_concepts":sorted(shared),
                         "query_concepts":sorted(requested)}
        }))
    ranked.sort(key=lambda x:(-x[0], -x[1], x[2]))
    return [row for _, _, _, row in ranked[:limit]]
