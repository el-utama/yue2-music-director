"""Calibrate retained excerpt descriptions against explicit local human observations."""
from collections import Counter
import math
from pathlib import Path

from . import human_feedback as hf, native_draft as nd, retained_source as rs

SCHEMA = "retained-critic-calibration-v1"
ANNOTATION_SCHEMA = "critic-excerpt-annotations-v1"
FIELDS = ("VOCAL", "INSTRUMENTS", "PHRASING", "DYNAMICS", "CHANGES", "TAIL", "LIMITS")
VERDICTS = ("agree", "disagree", "uncertain")


def _observations(packet):
    rows = []
    excerpts = packet["observations"]
    if not isinstance(excerpts, list) or len(excerpts) != 2:
        raise ValueError("Expected two retained neutral excerpts")
    for index, item in enumerate(excerpts, 1):
        start, end = item["start_seconds"], item["end_seconds"]
        if (any(type(v) not in (int, float) or not math.isfinite(v) for v in (start, end))
                or start < 0 or end <= start):
            raise ValueError("Invalid retained excerpt bounds")
        checks = item["checks"]
        if not isinstance(checks, list) or [r.get("field") for r in checks] != list(FIELDS):
            raise ValueError("Unexpected retained observation fields")
        for check in checks:
            status, text = check["status"], check["observation"]
            if not ((status == "unknown" and text is None)
                    or (status == "model_reported_unverified" and isinstance(text, str)
                        and 0 < len(text) <= 1000 and text.strip())):
                raise ValueError("Invalid retained observation status")
            rows.append({"excerpt": index, "field": check["field"],
                         "start_seconds": start, "end_seconds": end,
                         "model_status": status, "model_observation": text,
                         "human_verdict": None, "human_observation": None,
                         "comparison": "unannotated" if text is not None else "model_unknown"})
    return rows


def _annotate(rows, annotations, source, packet_hash):
    if annotations is None:
        return
    if (not isinstance(annotations, dict) or set(annotations) !=
            {"schema", "source", "listening_packet_sha256", "items"}
            or annotations["schema"] != ANNOTATION_SCHEMA
            or annotations["source"] != source
            or annotations["listening_packet_sha256"] != packet_hash
            or not isinstance(annotations["items"], list)
            or not 1 <= len(annotations["items"]) <= len(rows)):
        raise ValueError("Annotation source, packet or schema differs")
    index = {(r["excerpt"], r["field"]): r for r in rows}
    seen = set()
    for item in annotations["items"]:
        if (not isinstance(item, dict) or set(item) !=
                {"excerpt", "field", "verdict", "observation"}
                or type(item["excerpt"]) is not int or not isinstance(item["field"], str)
                or item["verdict"] not in VERDICTS or not isinstance(item["observation"], str)
                or not 0 < len(item["observation"].strip()) <= 2000):
            raise ValueError("Invalid explicit human excerpt annotation")
        key = item["excerpt"], item["field"]
        if key not in index or key in seen:
            raise ValueError("Unknown or duplicate excerpt field")
        seen.add(key)
        row = index[key]
        if row["model_status"] == "unknown" and item["verdict"] != "uncertain":
            raise ValueError("Unknown model claim cannot be marked agreement or disagreement")
        row.update(human_verdict=item["verdict"], human_observation=item["observation"],
                   comparison="model_unknown" if row["model_status"] == "unknown" else item["verdict"])


def inspect(repo, job, annotations=None):
    """Read only the original, exact retained source and existing local evidence."""
    repo = Path(repo)
    retained = rs.load(repo, job)
    feedback = hf.status(repo, retained, "original")
    key = feedback["source"]
    packet_hash = retained["result"]["listening_packet_sha256"]
    rows = _observations(retained["packet"])
    _annotate(rows, annotations, key, packet_hash)
    # Keep whole-take judgments separate from excerpt claims; never synthesize
    # item labels from free-form Director rationale or aggregate ratings.
    listening = [{"sequence": r["sequence"], "ratings": r["payload"]["ratings"],
                  "observations": r["payload"]["observations"]}
                 for r in feedback["listening"]]
    counts = Counter(r["comparison"] for r in rows)
    report = {"schema": SCHEMA, "source": key, "listening_packet_sha256": packet_hash,
              "status": "annotated_pilot" if annotations is not None else "human_excerpt_annotations_missing",
              "excerpt_comparisons": rows,
              "counts": {name: counts[name] for name in
                         ("agree", "disagree", "uncertain", "model_unknown", "unannotated")},
              "human_whole_take_listening": listening,
              "other_source_feedback_records": feedback["other_source_records"],
              "director_advisory": retained["result"]["director"],
              "asr_diagnostic": retained["row"]["lyric_screen"],
              "technical": {"headroom_pass": retained["report"]["headroom_pass"],
                            "duration_cap_screen_pass": retained["report"]["duration_cap_screen_pass"],
                            **{k: retained["row"]["acoustic"].get(k) for k in
                               ("duration_seconds", "integrated_lufs", "true_peak_dbtp", "loudness_range_lu")}},
              "audio_jobs_created": 0, "recognition_calls": 0, "critic_calls": 0,
              "provider_calls": 0, "artistic_acceptance": False,
              "revision_authorized": False, "publishing_authorized": False,
              "limits": ["Original take only; no feedback transfer across variants.",
                         "Neutral model descriptions are unverified, not ratings.",
                         "Human excerpt annotations are caller-supplied and their independence is not established by software.",
                         "Whole-take human ratings, ASR and technical screens are distinct evidence, not excerpt ground truth.",
                         "Counts describe this source only; no global accuracy, calibration threshold or quality score."]}
    # A concurrent change to retained source or ledger must not silently alter
    # which evidence was compared.
    again = rs.load(repo, job)
    if again != retained or hf.status(repo, again, "original") != feedback:
        raise ValueError("Retained evidence changed during calibration")
    return report
