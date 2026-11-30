"""Original bundled C7 demo; frozen intent, no private local file changes."""
from . import artistic_preflight as ap, native_draft as nd
from .phonetic_lyrics import load


def _item(name, section, count, intent, decision):
    return {"id": name, "priority": "must", "intent": intent,
            "planned_decision": decision,
            "check": {"kind": "section", "section": section, "voice": "Vocal",
                      "field": "attack_count", "op": "eq", "target": count}}


def inputs(repo):
    folder = repo/"examples/controlled-artistic-demo"
    brief = nd.load_brief(folder/"brief.json")
    intent = nd.read(folder/"intent.json")
    abc = (folder/"score.abc").read_bytes().decode("utf-8")
    # The counts are predeclared compositional hypotheses, not learned targets.
    plan = {"schema": "intent-revision-plan-v1",
            "parent_score_sha256": nd.digest(abc.encode("utf-8")),
            "lyrics_sha256": nd.digest(brief["lyrics"].encode("utf-8")),
            "language": "en", "target_section": "verse#1",
            "protected_sections": ["chorus#1", "verse#2", "chorus#2"],
            "constraints": intent["constraints"], "max_seconds": brief["duration_seconds"],
            "rubric": {"schema": "score-intent-rubric-v1", "items": [
                _item("verse_articulation", "verse#1", 32,
                      "Allow a separate attack for each of the 32 minimum dictionary syllables",
                      "Consider one same-pitch subdivision in the opening bar"),
                _item("first_hook", "chorus#1", 26,
                      "Preserve the first refrain", "Keep all existing refrain attacks"),
                _item("second_verse", "verse#2", 32,
                      "Preserve the second verse", "Keep all existing second-verse attacks"),
                _item("final_hook", "chorus#2", 26,
                      "Preserve the final refrain", "Keep all existing refrain attacks"),
                {"id": "audible_delivery", "priority": "prefer",
                 "intent": "The opening image should sound intelligible and natural",
                 "planned_decision": "Assess the actual singing after rendering",
                 "check": {"kind": "deferred", "reason": "vocal_delivery"}},
            ]}}
    report = ap.prepare(brief, intent, abc, plan, load(repo/"data/pronunciation/cmudict"))
    if report["status"] != "pair_proposed_offline":
        revision = report.get("revision") or {}
        review = (revision.get("baseline") or {}).get("review") or {}
        proposal = revision.get("proposal") or {}
        raise ValueError("Bundled demo preflight stopped: " + str({
            "preflight": report["reasons"], "revision": revision.get("reasons"),
            "hard_violations": review.get("hard_violations"),
            "fitting": proposal.get("reason"),
            "transitions": revision.get("transitions")}))
    # The approval binds the canonical serialized preflight, not mutable private files.
    return brief, intent, abc, report, nd.digest(nd._canonical(report))
