"""Offline preregistration for one controlled score-intervention experiment."""
from . import artist_run as ar, native_draft as nd, intent_revision as ir

SCHEMA = "controlled-artistic-preflight-v1"


def prepare(brief, intent, baseline, plan, lexicon):
    """Recompute the candidate; never trust a previously supplied result JSON.

    This is not an execution manifest or an authorization to use Studio.
    """
    ar.validate_intent(intent)
    ir.validate_plan(plan)
    report = {"schema": SCHEMA, "status": "retain_baseline", "reasons": [],
              "brief_sha256": nd.digest(nd._canonical(brief)),
              "intent_sha256": nd.digest(nd._canonical(intent)),
              "baseline_score_sha256": nd.digest(baseline.encode("utf-8")),
              "lyrics_sha256": nd.digest(brief["lyrics"].encode("utf-8")),
              "revision": None, "arms": None, "candidate_abc": None,
              "proposed_budget": {"new_score_jobs": 0, "song_jobs": 2,
                                  "recognition_calls": 2, "critic_calls": 0,
                                  "provider_calls": 0},
              "actual_song_jobs": 0, "actual_recognition_calls": 0,
              "actual_provider_calls": 0, "actual_critic_calls": 0,
              "actual_studio_calls": 0,
              "render_authorized": False, "execution_ready": False,
              "native_midi_verified": False, "configuration_verified": False,
              "artistic_acceptance": False,
              "limits": ["Local request comparison only, not an executable run.",
                         "Both arms must use separately journaled explicit-score routes.",
                         "Actual native settings, MIDI and saved conditioning require live checks.",
                         "One pair can assess one intervention, not general first-take quality."]}

    def stop(reason):
        report["reasons"].append(reason)
        return report

    if ar.route_for(intent) != "explicit_score":
        return stop("explicit_score_route_required")
    if brief["language"] != plan["language"]:
        return stop("brief_plan_language_mismatch")
    revision = ir.compare(baseline, brief["lyrics"], plan, lexicon)
    report["revision"] = {k: v for k, v in revision.items() if k != "candidate_abc"}
    if revision["status"] != "candidate_for_review":
        return stop("no_justified_revision")
    candidate = revision["candidate_abc"]
    if not isinstance(candidate, str) or candidate == baseline:
        return stop("candidate_score_unchanged_or_unavailable")
    # Same production review and exact same brief/intent for both arms.
    decisions = {key: ar.evaluate_plan(abc, brief, intent)
                 for key, abc in (("baseline", baseline), ("candidate", candidate))}
    if any(d["decision"] != "retain" for d in decisions.values()):
        report["production_reviews"] = decisions
        return stop("production_score_review_stopped")
    requests = {key: {**nd.request_for(brief), "abc": abc}
                for key, abc in (("baseline", baseline), ("candidate", candidate))}
    changed = sorted(k for k in requests["baseline"]
                     if requests["baseline"][k] != requests["candidate"][k])
    if changed != ["abc"]:
        return stop("unexpected_request_difference")
    report.update(status="pair_proposed_offline", candidate_abc=candidate,
                  request_difference_fields=changed,
                  common_request_sha256=nd.digest(nd._canonical(
                      {k: v for k, v in requests["baseline"].items() if k != "abc"})),
                  arms={key: {"score_sha256": nd.digest(request["abc"].encode("utf-8")),
                              "request_sha256": nd.digest(nd._canonical(request)),
                              "production_review": decisions[key]}
                        for key, request in requests.items()})
    return report
