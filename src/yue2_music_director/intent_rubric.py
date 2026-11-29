"""Explicit offline intent checks against freshly measured score evidence.

A rubric is a caller-authored test plan, never a generated artistic verdict.
Unsupported acoustic/semantic claims remain unknown; no authorization or edits.
"""
import hashlib
import json
import math
import operator
import re

from .composer_craft import analyze
from .musical_review import review_score

SCHEMA = "score-intent-rubric-v1"
OPS = {"ge":operator.ge, "le":operator.le, "eq":operator.eq}
SECTION_FIELDS = {
    "attack_count", "attack_density_per_second", "sounding_fraction",
    "pitch_range_semitones", "attack_pitch_mean", "internal_silent_gap_count",
    "longest_internal_silent_gap_seconds", "repeated_relative_bar_occurrences",
    "repeated_four_attack_windows",
}
CONTRAST_FIELDS = {
    "relative_window_multiset_jaccard", "attack_density_delta_per_second",
    "sounding_fraction_delta", "pitch_range_delta_semitones",
    "complete_attack_pitch_mean_delta_semitones",
}
REASONS = {
    "acoustic_arrangement", "vocal_delivery", "lyric_meaning",
    "phonetic_alignment", "harmonic_function", "human_preference",
}
BASE = {"id","priority","intent","planned_decision","check"}


def _text(value, maximum):
    return isinstance(value,str) and bool(value.strip()) and len(value)<=maximum


def _section(value):
    return _text(value,100) and re.fullmatch(r".+#[1-9][0-9]*",value) is not None


def validate(rubric):
    if (not isinstance(rubric,dict) or set(rubric)!={"schema","items"}
            or rubric["schema"]!=SCHEMA or not isinstance(rubric["items"],list)
            or not 1<=len(rubric["items"])<=24):
        raise ValueError("Expected one to 24 versioned rubric items")
    seen=set()
    for item in rubric["items"]:
        if (not isinstance(item,dict) or set(item)!=BASE or not _text(item["id"],64)
                or not re.fullmatch(r"[A-Za-z0-9_-]+",item["id"]) or item["id"] in seen
                or item["priority"] not in ("must","prefer")
                or not _text(item["intent"],500) or not _text(item["planned_decision"],500)):
            raise ValueError("Invalid or duplicate rubric item")
        seen.add(item["id"])
        c=item["check"]
        if not isinstance(c,dict):
            raise ValueError("Invalid rubric check")
        kind=c.get("kind")
        if kind=="deferred":
            if set(c)!={"kind","reason"} or c["reason"] not in REASONS:
                raise ValueError("Invalid deferred evidence domain")
            continue
        fields={"kind","voice","field","op","target"}
        if kind=="section":
            if set(c)!=fields|{"section"} or not _section(c["section"]) or c["field"] not in SECTION_FIELDS:
                raise ValueError("Unsupported section check")
        elif kind=="adjacent":
            if (set(c)!=fields|{"first","second"} or not _section(c["first"]) or not _section(c["second"])
                    or c["first"]==c["second"] or c["field"] not in CONTRAST_FIELDS):
                raise ValueError("Unsupported adjacent section check")
        else:
            raise ValueError("Unsupported rubric check")
        if (c["voice"] not in ("Vocal","Ins") or c["op"] not in OPS
                or type(c["target"]) not in (int,float) or not math.isfinite(c["target"])
                or abs(c["target"])>1_000_000):
            raise ValueError("Invalid rubric comparison")
    return rubric


def _measure(check, craft):
    kind=check["kind"]
    if kind=="deferred":
        return None,None,"requires_"+check["reason"]+"_evidence"
    if craft["status"]!="measured":
        return None,None,"score_craft_unassessable"
    if kind=="section":
        rows=craft["sections"]
        matches=[(i,row) for i,row in enumerate(rows) if row["section"]==check["section"]]
        location="sections"
    else:
        rows=craft["adjacent_contrasts"]
        matches=[(i,row) for i,row in enumerate(rows)
                 if row["first"]==check["first"] and row["second"]==check["second"]]
        location="adjacent_contrasts"
    if len(matches)!=1:
        return None,None,"section_or_adjacent_pair_unavailable"
    index,row=matches[0]
    voice=row[check["voice"]]
    field=check["field"]
    path=f"/craft/{location}/{index}/{check['voice']}/{field}"
    value=voice[field]
    if kind=="section":
        # Empty voices have measurable silence/attack counts, but not a
        # meaningful claim about melodic pattern recurrence.
        if field=="repeated_four_attack_windows" and not voice["four_attack_windows"]:
            return None,path,"no_complete_four_attack_window"
        if field=="repeated_relative_bar_occurrences" and not voice["sounding_bars"]:
            return None,path,"no_sounding_bar"
    elif field=="relative_window_multiset_jaccard":
        # A short or silent section has no comparable pattern vocabulary.
        by_id={row["section"]:row[check["voice"]] for row in craft["sections"]}
        if not all(by_id[key]["four_attack_windows"] for key in (check["first"],check["second"])):
            return None,path,"one_or_both_sections_lack_windows"
    if value is None:
        return None,path,"metric_unavailable"
    return value,path,None


def evaluate(abc, lyrics, rubric, *, constraints=None, max_seconds=None):
    validate(rubric)
    review=review_score(abc,lyrics,constraints=constraints,max_seconds=max_seconds)
    craft=analyze(abc)
    rows=[]
    for item in rubric["items"]:
        check=item["check"]
        observed,path,reason=_measure(check,craft)
        status=("unknown" if observed is None else
                "met" if OPS[check["op"]](observed,check["target"]) else "not_met")
        rows.append({**item,"status":status,"observed":observed,"evidence_path":path,"reason":reason})
    blocking=[row["id"] for row in rows if row["priority"]=="must" and row["status"]!="met"]
    advisory=[row["id"] for row in rows if row["priority"]=="prefer" and row["status"]!="met"]
    if review["hard_violations"] or review["status"] in ("blocked","unassessable") or blocking:
        status="blocked_or_unassessed"
    elif review["soft_flags"] or advisory:
        status="review_needed"
    else:
        status="specified_score_checks_met"
    raw=json.dumps(rubric,ensure_ascii=False,sort_keys=True,separators=(",",":"),allow_nan=False)
    return {"schema":"score-intent-evidence-v1","rubric_sha256":hashlib.sha256(raw.encode()).hexdigest(),
            "score_sha256":review["score_sha256"],"lyrics_sha256":review["lyrics_sha256"],
            "status":status,"items":rows,"blocking_item_ids":blocking,"advisory_item_ids":advisory,
            "review":review,"craft":craft,"render_authorized":False,
            "artistic_acceptance":False,"revision_authorized":False,
            "limits":"Caller-chosen notation checks, not universal quality targets. Intent and planned decision are declarations; observed metrics do not establish artistic causality. No audio or human evaluation."}
