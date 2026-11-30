"""One bounded symbolic lyric-capacity proposal, never a word-to-note map."""
from fractions import Fraction
import hashlib

from .music import NATIVE_LENGTHS, NativeUnsupported, ScoreError, parse_score, patch_score
from .musical_review import _notes
from .phonetic_lyrics import analyze as phonetic_analyze


SCHEMA = "lyric-fit-preview-v1"


def _hash(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _event(e):
    # Exclude source character offsets, which shift after the one local edit.
    return (e.voice, e.bar, e.section, e.kind, e.raw, e.offset, e.duration,
            e.chord, e.pitch, e.tied)


def _capacity(score, start, end):
    notes = _notes(score, "Vocal")
    attacks = [(a, b, p) for a, b, p in notes if start <= a < end]
    crossing = any(a < start < b or a < end < b for a, b, _ in notes)
    return {"attacks": len(attacks),
            "sounding_note_units": str(sum((min(b, end)-max(a, start)
                for a, b, _ in notes if a < end and b > start), Fraction(0))),
            "boundary_crossing_tie": crossing}


def preview(abc, lyrics, language, target, lexicon):
    report = {"schema": SCHEMA, "baseline_sha256": _hash(abc),
              "lyrics_sha256": _hash(lyrics), "target_section": target,
              "status": "unassessable", "reason": None, "baseline": None,
              "candidate": None, "candidate_abc": None, "edit": None,
              "render_authorized": False, "word_note_alignment_assessed": False,
              "musical_stress_assessed": False, "artistic_acceptance": False,
              "limits": ["Section aggregate only; no automatic line or syllable mapping.",
                         "One attack per dictionary syllable is a planning hypothesis, not a native requirement.",
                         "One same-pitch subdivision can change articulation; no acoustic benefit is established."]}

    def stop(reason, status="unassessable"):
        report.update(reason=reason, status=status)
        return report

    if language != "en":
        return stop("unsupported_language")
    phonetic = phonetic_analyze(lyrics, language, lexicon)
    report["dictionary_revision"] = phonetic["dictionary_revision"]
    report["dictionary_blob_sha"] = phonetic["dictionary_blob_sha"]
    try:
        score = parse_score(abc, native=True)
        if score.counts["Vocal"] > 2048:
            return stop("score_bar_limit")
        if score.sections["Vocal"] != score.sections["Ins"]:
            return stop("voice_section_mismatch")
        ids = list(dict.fromkeys(score.sections["Vocal"]))
        if ids != [s["section"] for s in phonetic["sections"]]:
            return stop("lyric_section_mismatch")
        if target not in ids:
            return stop("unknown_target_section")
        section = next(s for s in phonetic["sections"] if s["section"] == target)
        lines = section["lines"]
        if not lines:
            return stop("no_lexical_lines")
        if any(l["syllable_range"] is None for l in lines):
            return stop("unknown_syllable_range")
        bounds = [sum(l["syllable_range"][i] for l in lines) for i in (0, 1)]
        bars = [i for i, name in enumerate(score.sections["Vocal"]) if name == target]
        if bars != list(range(bars[0], bars[-1]+1)):
            return stop("noncontiguous_target")
        offsets = [Fraction(0)]
        for n in score.bar_lengths:
            offsets.append(offsets[-1]+n)
        start, end = offsets[bars[0]], offsets[bars[-1]+1]
        before = _capacity(score, start, end)
        report["baseline"] = {**before, "dictionary_syllable_range": bounds,
                              "attack_shortfall_under_hypothesis": max(0, bounds[0]-before["attacks"])}
        if before["boundary_crossing_tie"]:
            return stop("boundary_crossing_tie")
        if before["attacks"] >= bounds[0]:
            return stop("no_minimum_attack_shortfall", "no_proposal")
        events = [e for e in score.events if e.voice == "Vocal"]
        # Never split a tied event, an incoming tie, or an explicitly altered note.
        options = []
        for i, e in enumerate(events):
            if (e.section != target or e.kind != "note" or e.tied or e.accidental
                    or (i and events[i-1].tied)):
                continue
            half = e.duration / 2
            if half in NATIVE_LENGTHS:
                options.append((e, half))
        if not options:
            return stop("no_supported_equal_subdivision", "no_proposal")
        # Deterministic one edit: longest eligible note, then earliest position.
        e, half = min(options, key=lambda x: (-x[0].duration, x[0].bar, x[0].offset))
        token = e.letter + e.octave + str(int(half))
        edit = {"line": e.line, "start": e.start, "end": e.end, "old": e.raw,
                "new": token + token, "bar": e.bar+1}
        candidate = patch_score(score, [edit])
        parsed = parse_score(candidate, native=True)
        if (parsed.headers != score.headers or parsed.bar_lengths != score.bar_lengths
                or parsed.key_changes != score.key_changes or parsed.sections != score.sections
                or parsed.bar_chords != score.bar_chords):
            return stop("candidate_structure_changed", "no_proposal")
        old = [_event(x) for x in score.events]
        pos = next(i for i, x in enumerate(score.events) if x is e)
        expected = old[:pos] + [
            (e.voice, e.bar, e.section, e.kind, token, e.offset, half, e.chord, e.pitch, False),
            (e.voice, e.bar, e.section, e.kind, token, e.offset+half, half, e.chord, e.pitch, False)
        ] + old[pos+1:]
        if [_event(x) for x in parsed.events] != expected:
            return stop("candidate_event_preservation_failed", "no_proposal")
        after = _capacity(parsed, start, end)
        if (after["attacks"] != before["attacks"]+1 or
                after["sounding_note_units"] != before["sounding_note_units"] or
                after["boundary_crossing_tie"]):
            return stop("candidate_capacity_check_failed", "no_proposal")
        report.update(status="candidate_available", candidate_abc=candidate, edit=edit,
                      candidate={**after, "sha256": _hash(candidate),
                                 "dictionary_syllable_range": bounds,
                                 "attack_shortfall_under_hypothesis": max(0, bounds[0]-after["attacks"])})
        return report
    except (NativeUnsupported, ScoreError, KeyError, ZeroDivisionError, OverflowError) as exc:
        return stop("unsupported_or_invalid_score: " + str(exc))
