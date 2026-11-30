"""One hash-bound, caller-authored revision plan; no automatic acceptance."""
import hashlib
import json
import re

from .intent_rubric import evaluate, validate
from .lyric_fit import preview
from .musical_review import validate_constraints

SCHEMA = "intent-revision-plan-v1"
DEFERRED_STAGE = {
    "acoustic_arrangement": "audio", "vocal_delivery": "audio",
    "phonetic_alignment": "audio", "lyric_meaning": "human",
    "harmonic_function": "human", "human_preference": "human",
}
PLAN_FIELDS = {"schema", "parent_score_sha256", "lyrics_sha256", "language",
               "target_section", "protected_sections", "rubric", "constraints", "max_seconds"}


def _hash(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def _section(value):
    return isinstance(value, str) and len(value) <= 100 and re.fullmatch(r".+#[1-9][0-9]*", value)


def validate_plan(plan):
    if not isinstance(plan, dict) or set(plan) != PLAN_FIELDS or plan["schema"] != SCHEMA:
        raise ValueError("Expected versioned intent revision plan")
    for key in ("parent_score_sha256", "lyrics_sha256"):
        if not isinstance(plan[key], str) or not re.fullmatch(r"[0-9a-f]{64}", plan[key]):
            raise ValueError("Invalid parent fingerprint: " + key)
    if not isinstance(plan["language"], str) or not plan["language"]:
        raise ValueError("Explicit lyric language required")
    protected = plan["protected_sections"]
    if (not _section(plan["target_section"]) or not isinstance(protected, list)
            or len(protected) > 128 or not all(_section(s) for s in protected)
            or len(set(protected)) != len(protected) or plan["target_section"] in protected):
        raise ValueError("Invalid target or protected section list")
    validate(plan["rubric"])
    validate_constraints(plan["constraints"], plan["max_seconds"])
    return plan


def _stage(check):
    return DEFERRED_STAGE[check["reason"]] if check["kind"] == "deferred" else "score"


def _touches(check, target):
    return ((check["kind"] == "section" and check["section"] == target)
            or (check["kind"] == "adjacent" and target in (check["first"], check["second"])))


def _flags(review):
    return {_canonical(flag) for flag in review["soft_flags"]}


def compare(abc, lyrics, plan, lexicon):
    validate_plan(plan)
    report = {"schema": "intent-revision-preview-v1",
              "plan_sha256": _hash(_canonical(plan)),
              "parent_score_sha256": _hash(abc), "lyrics_sha256": _hash(lyrics),
              "target_section": plan["target_section"], "protected_sections": plan["protected_sections"],
              "status": "retain_baseline", "reasons": [], "baseline": None,
              "candidate": None, "candidate_abc": None, "transitions": [],
              "proposal": None, "render_authorized": False,
              "revision_authorized": False, "artistic_acceptance": False,
              "limits": ["Explicit caller-authored intent, not automatic brief interpretation.",
                         "Score checks only; deferred audio/human items stay unknown.",
                         "A candidate is a local review option, never accepted or rendered."]}

    def stop(reason):
        report["reasons"].append(reason)
        return report

    if report["parent_score_sha256"] != plan["parent_score_sha256"] or report["lyrics_sha256"] != plan["lyrics_sha256"]:
        return stop("parent_fingerprint_mismatch")
    if plan["language"] != "en":
        return stop("unsupported_language")

    def assess(score):
        return evaluate(score, lyrics, plan["rubric"], constraints=plan["constraints"],
                        max_seconds=plan["max_seconds"])

    baseline = assess(abc)
    report["baseline"] = baseline
    if baseline["review"]["status"] in ("blocked", "unassessable"):
        return stop("baseline_score_blocked_or_unassessed")
    sections = baseline["review"]["metrics"]["section_order"]
    if any(s not in sections for s in [plan["target_section"], *plan["protected_sections"]]):
        return stop("unknown_target_or_protected_section")
    # No new edit merely to make a deferred metric look complete.
    if not any(row["status"] == "not_met" and _touches(row["check"], plan["target_section"])
               for row in baseline["items"]):
        return stop("no_unmet_target_score_check")

    fitting = preview(abc, lyrics, plan["language"], plan["target_section"], lexicon)
    # The candidate is withheld on failure, but the local diagnostic remains.
    report["proposal"] = {k: v for k, v in fitting.items() if k != "candidate_abc"}
    if fitting["status"] != "candidate_available":
        return stop("no_bounded_fitting_candidate")
    candidate = fitting["candidate_abc"]
    after = assess(candidate)
    report["candidate"] = after

    for old, new in zip(baseline["items"], after["items"]):
        if old["id"] != new["id"]:
            raise ValueError("Rubric identity changed")
        report["transitions"].append({"id": old["id"], "priority": old["priority"],
            "stage": _stage(old["check"]), "before": old["status"], "after": new["status"],
            "before_observed": old["observed"], "after_observed": new["observed"]})
    if after["review"]["status"] in ("blocked", "unassessable"):
        report["reasons"].append("candidate_score_blocked_or_unassessed")
    if _flags(after["review"]) - _flags(baseline["review"]):
        report["reasons"].append("new_score_review_flag")
    if after["blocking_item_ids"]:
        report["reasons"].append("mandatory_checks_unmet_or_unknown")
    if any(t["before"] == "met" and t["after"] != "met"
           or t["before"] == "not_met" and t["after"] == "unknown" for t in report["transitions"]):
        report["reasons"].append("rubric_status_regression")
    if not any(old["status"] == "not_met" and new["status"] == "met"
               and _touches(old["check"], plan["target_section"])
               for old, new in zip(baseline["items"], after["items"])):
        report["reasons"].append("no_target_check_resolved")
    if not report["reasons"]:
        report.update(status="candidate_for_review", candidate_abc=candidate)
    return report
