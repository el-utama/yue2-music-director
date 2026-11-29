"""Descriptive historical-reference profiles, not native-score calibration or quality targets."""
from collections import Counter
import hashlib
import json
import math
from pathlib import Path
from statistics import median

from . import knowledge_bank as kb

SCHEMA = "historical-reference-profile-v1"
METRICS = {
    "vocal_pitch_range_semitones": "Written pitch span over lyric-bearing MusicXML parts; not an acoustic range.",
    "melodic_step_fraction": "Existing MusicXML document-order adjacent pitch events, nonzero interval up to two semitones; rests reset. Ties not merged.",
    "melodic_leap_fraction": "Existing document-order adjacent pitch events exceeding two semitones; not time-aligned native attacks.",
    "melodic_repeat_fraction": "Existing adjacent equal-pitch event ratio; tied continuations may contribute.",
    "melodic_ascending_fraction": "Existing adjacent rising pitch event ratio; not a phrase contour measure.",
    "notated_vocal_rest_events": "Written rest-event count, not duration, audible silence or breathing.",
    "lyric_bearing_notes": "Written notes with lyric text; not sung words or syllable alignment.",
    "auto_harmony_parse_fraction": "Recognized automatic RomanText tokens divided by recognized plus unparsed tokens.",
    "auto_harmony_slash_symbol_fraction": "Slash-spelling fraction of recognized automatic tokens; not a functional-harmony count.",
    "auto_harmony_distinct_symbol_fraction": "Distinct spellings over recognized automatic tokens; not chord durations or cadences.",
}


def _distribution(rows, name):
    observed = []
    missing = []
    for row in rows:
        value = row["metrics"][name]
        if type(value) not in (int,float) or not math.isfinite(value):
            missing.append(row["work_id"])
        else:
            observed.append(value)
    return {"n":len(observed),"missing_work_ids":missing,
            "min":min(observed) if observed else None,
            "median":median(observed) if observed else None,
            "max":max(observed) if observed else None}


def _group(rows):
    return {"works":len(rows),"work_ids":[r["work_id"] for r in rows],
            "composers":dict(sorted(Counter(r["composer"] for r in rows).items())),
            "languages":dict(sorted(Counter(r["language"] for r in rows).items())),
            "metrics":{name:_distribution(rows,name) for name in METRICS}}


def profile(root):
    """Read the pinned bundled manifest and checksum-validated assets afresh."""
    root=Path(root)
    manifest_path=root/"manifest.json"
    if manifest_path.stat().st_size>1_000_000:
        raise ValueError("Reference manifest exceeds size limit")
    raw=manifest_path.read_bytes()
    manifest=json.loads(raw.decode("utf-8"))
    if not 1<=len(manifest["works"])<=200:
        raise ValueError("Reference profile requires 1 to 200 works")
    rows=[]
    for meta, _lyrics, _harmony, features in kb.records(root):
        rows.append({"work_id":meta["work_id"],"composer":meta["composer"],
                     "genre":meta["genre"],"language":meta["language"],"rights":meta["rights"],
                     "source_revision":meta["source_revision"],
                     "asset_hashes":{k:v["git_blob_sha"] for k,v in meta["assets"].items()},
                     "metrics":{name:features.get(name) for name in METRICS}})
    if manifest_path.read_bytes()!=raw:
        raise ValueError("Reference manifest changed during profiling")
    rows.sort(key=lambda r:r["work_id"])
    genres=sorted({r["genre"] for r in rows})
    return {"schema":SCHEMA,"manifest_sha256":hashlib.sha256(raw).hexdigest(),
            "source_revision":kb.SOURCE_REV,"score_dialect":"compressed MusicXML (MXL)",
            "harmony_dialect":"automatic RomanText annotations",
            "metric_contract":"knowledge-index-v3 existing descriptor definitions",
            "metric_definitions":METRICS,"works":rows,"overall_descriptive_only":_group(rows),
            "by_manifest_genre":{genre:_group([r for r in rows if r["genre"]==genre]) for genre in genres},
            "native_score_thresholds_calibrated":False,"independent_genre_sample":False,
            "modern_genre_coverage":False,"artistic_acceptance":False,
            "provider_calls":0,"studio_calls":0,
            "limits":["Work-weighted min/median/max only; no genre percentile targets.",
                      "Small historical source; composer, genre, language and song cycle are confounded.",
                      "Document-order pitch events are not tie-merged native ABC attacks or exact performed timing.",
                      "No automatic section conversion, word alignment, harmonic function or acoustic assessment.",
                      "No Libretto data or implementation imported."]}
