"""Versioned text evidence for editorial review, not an artistic quality score."""
from collections import Counter
import re
import unicodedata

from .prosody import parse_lyrics, estimate_syllables
from .music import native_section

VERSION = "lyric-craft-evidence-v1"
GUIDANCE = (
    "Use these local textual observations to locate concrete lines for editorial review. "
    "Exact chorus and refrain recurrence may be deliberate; a repeated verse or unchanged "
    "bridge is a question about development, not a mandatory rejection. Check whether the "
    "second verse adds an event, object, consequence or changed perspective; inspect the "
    "narrator's agency, specific imagery, emotional progression and the ending against the "
    "brief. Judge hook memorability, cliche, rhyme and natural syntax from the actual lyrics; "
    "pronoun tokens do not establish narrator identity, spelling tails are not phonetic rhyme, "
    "and rough English syllable counts are not stress or timing alignment. No automatic "
    "quality score, mandatory form, or rejection based solely on these observations."
)
PRONOUNS = {
    "first_singular": frozenset(("i", "me", "my", "mine", "myself")),
    "first_plural": frozenset(("we", "us", "our", "ours", "ourselves")),
    "second": frozenset(("you", "your", "yours", "yourself", "yourselves")),
    "third": frozenset(("he", "him", "his", "she", "her", "hers", "they", "them", "their", "theirs")),
}


def words(line):
    normalized = unicodedata.normalize("NFKC", line).casefold().replace("’", "'")
    return tuple(re.findall(r"[^\W_]+(?:'[^\W_]+)*", normalized))


def evidence(lyrics, language):
    """Return bounded line-indexed observations, excluding standalone stage cues."""
    groups = parse_lyrics(lyrics)
    if len(lyrics) > 20000 or len(groups) > 24 or sum(len(g["lines"]) for g in groups) > 120:
        raise ValueError("Lyric craft input exceeds bounds")
    rows, prior_verse, chorus_history = [], None, []
    occurrences = Counter()
    for group in groups:
        name = native_section(group["name"])
        occurrences[name] += 1
        key = f"{name}#{occurrences[name]}"
        lines = [(i, line, words(line)) for i, line in enumerate(group["lines"], 1)
                 if not (line.startswith("(") and line.endswith(")"))]
        lines = [(i, line, w) for i, line, w in lines if w]
        keys = [w for _, _, w in lines]
        vocabulary = set(t for w in keys for t in w)
        repeats = Counter(keys)
        row = {"section":key, "sung_text_lines":len(lines),
               "within_section_repeated_line_indices":[i for i, _, w in lines if repeats[w] > 1],
               "unique_word_count":len(vocabulary)}
        if language == "en":
            counts = [estimate_syllables(line) for _, line, _ in lines]
            pronouns = Counter()
            for w in keys:
                for token in w:
                    # Count contraction stems only when they are pronouns.
                    stem = token.split("'")[0]
                    for label, members in PRONOUNS.items():
                        if stem in members:
                            pronouns[label] += 1
            # Exact spelling tails only; eye rhyme and pronunciation differ.
            tails = {}
            for i, _, w in lines:
                last = w[-1]
                if len(last) >= 3 and last.isascii():
                    tails.setdefault(last[-3:], []).append(i)
            row.update({"english_syllables":[{"line":i,"rough":n} for (i,_,_),n in zip(lines,counts)],
                        "english_syllable_span":max(counts)-min(counts) if counts else None,
                        "english_pronoun_token_counts":{label:pronouns[label] for label in PRONOUNS},
                        "same_three_letter_ending_line_groups":[v for v in tails.values() if len(v)>1]})
        if name == "verse" and keys:
            if prior_verse is not None:
                prev_key, prev_lines, prev_words = prior_verse
                row["prior_verse"] = {"section":prev_key,
                    "matching_line_indices":[i for i,_,w in lines if w in prev_lines],
                    "new_distinct_word_count":len(vocabulary-prev_words),
                    "distinct_word_count":len(vocabulary)}
            prior_verse = key, set(keys), vocabulary
        if name == "chorus" and keys:
            if chorus_history:
                prev_key, prev_lines = chorus_history[-1]
                row["prior_chorus"] = {"section":prev_key,
                    "matching_line_indices":[i for i,_,w in lines if w in prev_lines],
                    "exact_normalized_sequence":keys == prev_lines}
            chorus_history.append((key, keys))
        rows.append(row)
    return {"schema":VERSION, "guidance":GUIDANCE, "language":language,
            "sections":rows, "artistic_quality_assessed":False,
            "phonetic_rhyme_assessed":False, "stress_or_alignment_assessed":False}
