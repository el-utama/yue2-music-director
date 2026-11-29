"""Conservative written-duration evidence for historical monophonic vocal parts.

Measure serialized explicit note/rest durations in quarter-note units.
Not a meter timeline, unfolded performance, breath or linguistic phrase map.
"""
from collections import Counter
from fractions import Fraction
import hashlib
import json
from pathlib import Path
from statistics import median

from . import knowledge_bank as kb
from .reference_profile import _distribution

SCHEMA = "historical-reference-rhythm-v1"
FIELDS = (
    "written_attack_count", "written_tie_continuations",
    "explicit_note_quarters", "explicit_rest_quarters",
    "explicit_rest_duration_fraction", "attacks_per_written_quarter",
    "median_attack_duration_quarters", "rest_delimited_run_count",
    "median_rest_delimited_run_quarters", "longest_rest_delimited_run_quarters",
    "longest_explicit_rest_run_quarters",
)
STEPS = {"C":0,"D":2,"E":4,"F":5,"G":7,"A":9,"B":11}


class Unsupported(ValueError):
    """The entire stream is excluded rather than partially estimated."""


def _positive(text, label):
    try:
        value = int(text)
    except (TypeError, ValueError) as exc:
        raise Unsupported("invalid_"+label) from exc
    if not 1 <= value <= 1_000_000:
        raise Unsupported("invalid_"+label)
    return value


def _pitch(note):
    p=note.find("pitch")
    if p is None or p.findtext("step") not in STEPS:
        raise Unsupported("unpitched_or_missing_pitch")
    try:
        octave=int(p.findtext("octave"))
        alter=Fraction(p.findtext("alter","0"))
    except (ValueError,TypeError,ZeroDivisionError) as exc:
        raise Unsupported("invalid_pitch") from exc
    if not -1<=octave<=10 or not -2<=alter<=2:
        raise Unsupported("invalid_pitch")
    return 12*(octave+1)+STEPS[p.findtext("step")]+alter


def _ties(note):
    values=[n.get("type") for n in note.findall("tie")]
    visual=[n.get("type") for n in note.findall("notations/tied")]
    if (len(set(values))!=len(values) or not set(values)<={"start","stop"}
            or visual and (len(set(visual))!=len(visual) or set(visual)!=set(values))):
        raise Unsupported("unsupported_or_inconsistent_tie")
    return set(values)


def analyze(root, *, ignore_untimed_grace=False):
    """Whole-part measurement only when exactly one serial vocal stream is supported."""
    blank={k:None for k in FIELDS}
    try:
        vocal=[p for p in root.findall("part") if p.findall(".//lyric/text")]
        if len(vocal)!=1:
            raise Unsupported("expected_one_lyric_bearing_part")
        part=vocal[0]
        divisions=None
        voice=None
        staff=None
        pending=None
        attacks=[]
        runs=[]
        gaps=[]
        current=Fraction(0)
        gap=Fraction(0)
        continuations=0
        ornaments=0
        written=0
        for measure in part.findall("measure"):
            for node in measure:
                if node.tag=="attributes":
                    if node.find("divisions") is not None:
                        divisions=_positive(node.findtext("divisions"),"divisions")
                    if node.find("staves") is not None and node.findtext("staves")!="1":
                        raise Unsupported("multiple_staves")
                elif node.tag in ("backup","forward"):
                    raise Unsupported("nonserial_voice_timing")
                elif node.tag=="note":
                    written+=1
                    if written>20000:
                        raise Unsupported("event_limit")
                    if not ignore_untimed_grace and any(node.find(tag) is not None for tag in ("chord","grace","cue")):
                        raise Unsupported("chord_grace_or_cue")
                    if node.find("chord") is not None:
                        raise Unsupported("chord_event")
                    if node.find("cue") is not None:
                        raise Unsupported("cue_event")
                    v=node.findtext("voice","1")
                    s=node.findtext("staff","1")
                    if (voice is not None and v!=voice) or (staff is not None and s!=staff):
                        raise Unsupported("multiple_voice_or_staff")
                    voice,staff=v,s
                    if node.find("grace") is not None:
                        # MusicXML grace events have no written duration. Omit only
                        # the narrow untimed, untexted, untied pitched subset from
                        # measured duration, not from a hypothetical performance.
                        if (node.find("duration") is not None or node.find("lyric") is not None
                                or node.find("rest") is not None or _ties(node) or pending is not None):
                            raise Unsupported("unsupported_grace_event")
                        _pitch(node)
                        ornaments+=1
                        continue
                    if divisions is None:
                        raise Unsupported("missing_divisions")
                    duration=Fraction(_positive(node.findtext("duration"),"duration"),divisions)
                    ties=_ties(node)
                    if node.find("rest") is not None:
                        if ties or pending is not None:
                            raise Unsupported("tie_interrupted_by_rest")
                        if current:
                            runs.append(current)
                            current=Fraction(0)
                        gap+=duration
                        continue
                    pitch=_pitch(node)
                    if gap:
                        gaps.append(gap)
                        gap=Fraction(0)
                    if pending is not None:
                        if "stop" not in ties or pitch!=pending:
                            raise Unsupported("unmatched_tie_continuation")
                        attacks[-1]+=duration
                        continuations+=1
                    else:
                        if "stop" in ties:
                            raise Unsupported("unmatched_tie_stop")
                        attacks.append(duration)
                    pending=pitch if "start" in ties else None
                    current+=duration
        if pending is not None:
            raise Unsupported("unclosed_tie")
        if current:
            runs.append(current)
        if gap:
            gaps.append(gap)
        if not attacks:
            raise Unsupported("no_sounding_attacks")
        sound=sum(attacks,Fraction(0))
        rest=sum(gaps,Fraction(0))
        total=sound+rest
        values={
            "written_attack_count":len(attacks),
            "written_tie_continuations":continuations,
            "explicit_note_quarters":float(sound),
            "explicit_rest_quarters":float(rest),
            "explicit_rest_duration_fraction":float(rest/total),
            "attacks_per_written_quarter":float(len(attacks)/total),
            "median_attack_duration_quarters":float(median(attacks)),
            "rest_delimited_run_count":len(runs),
            "median_rest_delimited_run_quarters":float(median(runs)),
            "longest_rest_delimited_run_quarters":float(max(runs)),
            "longest_explicit_rest_run_quarters":float(max(gaps,default=0)),
        }
        result={"status":"measured","reason":None,"metrics":values}
        if ignore_untimed_grace:
            result["omitted_untimed_grace_events"]=ornaments
        return result
    except Unsupported as exc:
        return {"status":"unassessable","reason":str(exc),"metrics":blank}


def _group(rows):
    return {"works":len(rows),"measured":sum(r["status"]=="measured" for r in rows),
            "unassessable":sum(r["status"]=="unassessable" for r in rows),
            "metrics":{k:_distribution(rows,k) for k in FIELDS}}


def profile(root, *, ignore_untimed_grace=False):
    root=Path(root)
    manifest=root/"manifest.json"
    if manifest.stat().st_size>1_000_000:
        raise ValueError("Reference manifest exceeds size limit")
    raw=manifest.read_bytes()
    if not 1<=len(json.loads(raw)["works"])<=200:
        raise ValueError("Reference profile requires 1 to 200 works")
    rows=[]
    for meta, _lyrics, _harmony, _features in kb.records(root):
        item=meta["assets"]["score"]
        xml=kb.score_xml(kb.asset(root,item))
        result=analyze(xml,ignore_untimed_grace=ignore_untimed_grace)
        if ignore_untimed_grace:
            vocal=[p for p in xml.findall("part") if p.findall(".//lyric/text")]
            result["notation_inventory"]={tag:sum(len(p.findall(".//note/"+tag)) for p in vocal)
                                          for tag in ("grace","chord","cue")}
            result["v1_status"]=analyze(xml)["status"]
        rows.append({"work_id":meta["work_id"],"genre":meta["genre"],
                     "composer":meta["composer"],"source_revision":meta["source_revision"],
                     "score_blob_sha":item["git_blob_sha"],**result})
    if manifest.read_bytes()!=raw:
        raise ValueError("Reference manifest changed during profiling")
    rows.sort(key=lambda r:r["work_id"])
    report={"schema":SCHEMA,"manifest_sha256":hashlib.sha256(raw).hexdigest(),
            "score_dialect":"MusicXML written serial duration subset",
            "works":rows,"overall":_group(rows),
            "by_manifest_genre":{g:_group([r for r in rows if r["genre"]==g])
                                 for g in sorted({r["genre"] for r in rows})},
            "excluded_reasons":dict(sorted(Counter(r["reason"] for r in rows if r["reason"]).items())),
            "native_thresholds_calibrated":False,"artistic_acceptance":False,
            "provider_calls":0,"studio_calls":0,
            "limits":["Quarter-note units, not seconds or a complete metric timeline.",
                      "No repeat unfolding, implicit measure padding or inference of unnotated gaps.",
                      "Rest-delimited runs are notation proxies, not verified phrases or breaths.",
                      "Whole-part abstention for unsupported constructs; no partial estimates.",
                      "Small historical population; no modern genre norms or phonetic alignment."]}
    if ignore_untimed_grace:
        report["schema"]="historical-reference-rhythm-v2-untimed-grace"
        report["limits"].append("Untimed untexted untied pitched grace notes are counted separately and omitted from explicit-duration metrics; performance timing attributes are not realized.")
        report["coverage_comparison"]={"v1_measured":sum(r["v1_status"]=="measured" for r in rows),
                                       "v2_measured":report["overall"]["measured"],
                                       "newly_measured_ids":[r["work_id"] for r in rows if r["v1_status"]!="measured" and r["status"]=="measured"],
                                       "regressed_ids":[r["work_id"] for r in rows if r["v1_status"]=="measured" and r["status"]!="measured"]}
    return report
