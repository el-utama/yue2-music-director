"""Explicit offline musical craft evidence from the supported native ABC subset.

Not an arrangement, cadence, acoustic or aesthetic evaluator. Never edits the
score or changes the existing score-review policy.
"""
from collections import Counter
from fractions import Fraction
from itertools import groupby
import hashlib

from .music import parse_score, ScoreError, NativeUnsupported
from .musical_review import _notes

VERSION = "composer-craft-evidence-v1"
LIMITS = {"bars": 2048, "sections": 128, "attacks": 20000}


def _motifs(attacks):
    # Four successive attacks wholly inside one section; relative pitch,
    # exact onset displacement and duration in native note units. Internal
    # rests are encoded in displacements, not treated as separate attacks.
    result = Counter()
    for i in range(len(attacks)-3):
        window = attacks[i:i+4]
        start, _, pitch = window[0]
        signature = tuple((a-start,b-a,p-pitch) for a,b,p in window)
        result[signature] += 1
    return result


def _bar_pattern(notes, start, end):
    clipped = [(max(a,start)-start,min(b,end)-max(a,start),p,a>=start)
               for a,b,p in notes if a<end and b>start]
    if not clipped:
        return None
    base = clipped[0][2]
    # Include bar length and whether first/other events are carried sustains.
    return end-start,tuple((at,duration,p-base,attack) for at,duration,p,attack in clipped)


def _voice(notes, bars, offsets, seconds):
    start,end = offsets[bars[0]],offsets[bars[-1]+1]
    sounding = [(max(a,start),min(b,end),p) for a,b,p in notes if a<end and b>start]
    attacks = [(a,b,p) for a,b,p in notes if start<=a<end and b<=end]
    attack_count = sum(start<=a<end for a,_,_ in notes)
    pitches = [p for _,_,p in sounding]
    gap = [(b[0]-a[1])*seconds for a,b in zip(sounding,sounding[1:]) if b[0]>a[1]]
    # Use original spans for tie/carry identity at section boundaries.
    patterns = Counter(p for bar in bars
                       if (p:=_bar_pattern(notes,offsets[bar],offsets[bar+1])) is not None)
    motifs = _motifs(attacks)
    span = end-start
    total = sum((b-a for a,b,_ in sounding),Fraction(0))
    return {
        "attack_count":attack_count,
        "attack_density_per_second":float(Fraction(attack_count,1)/(span*seconds)),
        "sounding_fraction":float(total/span),
        "pitch_range_semitones":max(pitches)-min(pitches) if pitches else None,
        "attack_pitch_mean":sum(p for _,_,p in attacks)/len(attacks) if attacks else None,
        "complete_section_attacks":len(attacks),
        "internal_silent_gap_count":len(gap),
        "longest_internal_silent_gap_seconds":float(max(gap,default=0)),
        "sounding_bars":sum(patterns.values()),
        "distinct_relative_bar_patterns":len(patterns),
        "repeated_relative_bar_occurrences":sum(n-1 for n in patterns.values()),
        "four_attack_windows":sum(motifs.values()),
        "distinct_relative_four_attack_windows":len(motifs),
        "repeated_four_attack_windows":sum(n-1 for n in motifs.values()),
    }, motifs


def _comparison(a,b,ma,mb):
    # Multiset overlap: no inference of motive function or phrase boundary.
    shared=sum((ma&mb).values())
    denom=sum((ma|mb).values())
    def delta(field):
        x,y=a[field],b[field]
        return None if x is None or y is None else y-x
    return {"shared_relative_four_attack_windows":shared,
            "relative_window_multiset_jaccard":shared/denom if denom else None,
            "attack_density_delta_per_second":delta("attack_density_per_second"),
            "sounding_fraction_delta":delta("sounding_fraction"),
            "pitch_range_delta_semitones":delta("pitch_range_semitones"),
            "complete_attack_pitch_mean_delta_semitones":delta("attack_pitch_mean")}


def analyze(abc):
    report = {"schema":VERSION,"score_sha256":hashlib.sha256(abc.encode()).hexdigest(),
              "status":"unassessable","reason":None,"sections":[],"adjacent_contrasts":[],
              "render_authorized":False,"artistic_quality_assessed":False,
              "acoustic_arrangement_assessed":False,"cadence_function_assessed":False,
              "limits":"Relative four-attack windows and bars are exact notation proxies, not verified motifs. Chord spellings are explicit symbols, not harmonic duration or function. Silence is not a breath or singing claim."}
    try:
        score = parse_score(abc,native=True)
        if score.sections["Vocal"]!=score.sections["Ins"]:
            raise ScoreError("Voice section grid mismatch")
        notes = {v:_notes(score,v) for v in ("Vocal","Ins")}
    except NativeUnsupported as exc:
        report["reason"]="unsupported_local_notation: "+str(exc)
        return report
    except (ScoreError,ValueError,KeyError,ZeroDivisionError,OverflowError) as exc:
        report.update(status="invalid",reason=str(exc))
        return report
    count=score.counts["Vocal"]
    groups=[(label,list(indices)) for label,indices in
            groupby(range(count),key=lambda i:score.sections["Vocal"][i])]
    if (count>LIMITS["bars"] or len(groups)>LIMITS["sections"]
            or sum(map(len,notes.values()))>LIMITS["attacks"]):
        report["reason"]="craft analysis size limit"
        return report
    if len({label for label,_ in groups}) != len(groups):
        report["reason"]="noncontiguous section occurrences"
        return report
    offsets=[Fraction(0)]
    for length in score.bar_lengths:
        offsets.append(offsets[-1]+length)
    seconds=Fraction(score.headers["L"])*240/int(score.headers["Q"].split("=")[1])
    previous=None
    for label,bars in groups:
        row={"section":label,"bars":len(bars),
             "duration_seconds":float((offsets[bars[-1]+1]-offsets[bars[0]])*seconds)}
        motifs={}
        for voice in notes:
            row[voice],motifs[voice]=_voice(notes[voice],bars,offsets,seconds)
        symbols=[s for bar in bars for s in score.bar_chords.get(("Vocal",bar),[])]
        row["harmony_symbols"]={"explicit_symbol_count":len(symbols),
            "distinct_spellings":len(set(symbols)),
            "bars_with_explicit_symbols":sum(bool(score.bar_chords.get(("Vocal",bar))) for bar in bars),
            "first_explicit_symbol":symbols[0] if symbols else None,
            "last_explicit_symbol":symbols[-1] if symbols else None,
            "successive_spelling_changes":sum(a!=b for a,b in zip(symbols,symbols[1:]))}
        if previous:
            old, old_motifs=previous
            contrast={"first":old["section"],"second":label}
            for voice in notes:
                contrast[voice]=_comparison(old[voice],row[voice],old_motifs[voice],motifs[voice])
            report["adjacent_contrasts"].append(contrast)
        report["sections"].append(row)
        previous=row,motifs
    report["status"]="measured"
    return report
