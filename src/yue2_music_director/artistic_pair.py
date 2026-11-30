"""Explicitly authorized, sequential C7 arms; reuse the native draft transaction."""
import json
from pathlib import Path

from . import artistic_preflight as ap, native_draft as nd
from .operation_lock import lock
from .phonetic_lyrics import load
from .duration_fit import controlled_pair_margin

SCHEMA = "controlled-artistic-pair-v1"
EVIDENCE = ("brief.json", "request.json", "artist-policy.json", "journal_song.json",
            "submission-response.json", "score-review.json", "saved-score.abc",
            "saved-score-review.json", "report.json", "acoustic.json",
            "recognition/receipt.json", "recognition/submission.json", "recognition/recognition.json")


def inputs(repo):
    local = repo / "local"
    files = {"brief": local/"brief.json", "intent": local/"intent.json",
             "score": local/"score.abc", "plan": local/"revision-plan.json",
             "preflight": local/"c7-preflight.json"}
    for key, path in files.items():
        limit = 800_000 if key == "score" else 8_000_000 if key == "preflight" else 100_000
        if path.stat().st_size > limit:
            raise ValueError("Pair input exceeds size limit: " + key)
    brief = nd.load_brief(files["brief"])
    intent, plan = (nd.read(files[key]) for key in ("intent", "plan"))
    abc = files["score"].read_bytes().decode("utf-8")
    raw = files["preflight"].read_bytes()
    preflight = ap.prepare(brief, intent, abc, plan,
                           load(repo/"data/pronunciation/cmudict") if plan["language"] == "en" else {})
    if preflight["status"] != "pair_proposed_offline" or nd._canonical(json.loads(raw)) != nd._canonical(preflight):
        raise ValueError("Preflight is stale, changed or lacks a justified candidate")
    return brief, intent, abc, preflight, nd.digest(raw)


def _snapshot(draft, brief, intent, abc, expected, config=None):
    report = nd.read(draft/"report.json")
    journal = nd.read(draft/"journal_song.json")
    request = {**nd.request_for(brief), "abc": abc}
    configuration = journal.get("reference_configuration")
    if (not isinstance(configuration, dict) or not configuration
            or config is not None and configuration != config
            or nd.read(draft/"request.json") != request
            or nd.read(draft/"brief.json") != brief
            or nd.read(draft/"artist-policy.json") != {"intent": intent, "planner_configuration": config}
            or expected["request_sha256"] != nd.digest(nd._canonical(request))
            or report.get("request_sha256") != expected["request_sha256"]
            or journal.get("request_sha256") != expected["request_sha256"]
            or report.get("brief_sha256") != nd.digest(nd._canonical(brief))
            or journal.get("brief_sha256") != report["brief_sha256"]
            or journal.get("state") != "COMPLETED"
            or report.get("schema") != "native-draft-v1"
            or report.get("generation_path") != "explicit_score"
            or report.get("artistic_intent") != intent
            or report.get("automatic_acceptance") is not False
            or report.get("saved_score_verified") is not True
            or report.get("actual_lyric_conditioning_verified") is not True
            or "audio_identity_recovery" in report
            or any(not isinstance(report.get(k), str) or not report[k] or journal.get(k) != report[k]
                   for k in ("job_id", "song_id", "audio_sha256"))):
        raise ValueError("Completed pair arm identity or configuration differs")
    pre = nd.read(draft/"score-review.json")
    saved = (draft/"saved-score.abc").read_bytes().decode("utf-8")
    post = nd.read(draft/"saved-score-review.json")
    if (pre != report.get("score_review") or pre.get("score_sha256") != expected["score_sha256"]
            or pre.get("structural_review") != expected["production_review"]
            or not isinstance(pre.get("midi"), dict) or not pre["midi"]
            or post != report.get("saved_score_review")
            or post.get("score_sha256") != nd.digest(saved.encode("utf-8"))
            or nd.score_signature(saved, native=True) != nd.score_signature(abc, native=True)):
        raise ValueError("Pair arm score conditioning differs")
    audio = Path(report["audio"])
    acoustic = nd.read(draft/"acoustic.json")
    receipt = nd.read(draft/"recognition/receipt.json")
    submission = nd.read(draft/"recognition/submission.json")
    sha = report["audio_sha256"]
    if (not audio.is_absolute() or audio.suffix.lower() != ".flac" or not audio.is_file()
            or nd._sha(audio) != sha or acoustic != report.get("acoustic")
            or acoustic.get("sha256") != sha or receipt.get("audio_sha256") != sha
            or receipt.get("state") != "RESPONSE_RECEIVED" or submission.get("audio_sha256") != sha
            or submission.get("provider") != "whisper"
            or submission.get("language_requested") != brief["language"]):
        raise ValueError("Pair arm audio or recognition identity differs")
    return {"schema": "controlled-artistic-arm-v1", "configuration": configuration,
            "request_sha256": expected["request_sha256"], "audio_sha256": sha,
            "audio": str(audio), "job_id": report["job_id"], "song_id": report["song_id"],
            "headroom_pass": report["headroom_pass"], "duration_cap_screen_pass": report["duration_cap_screen_pass"],
            "native_completion": report.get("native_completion"),
            "lyric_screen": report["lyric_screen"], "acoustic": acoustic,
            "evidence_sha256": {name: nd._sha(draft/name) for name in EVIDENCE},
            "artistic_acceptance": False}


def _immutable(path, value):
    if path.exists():
        if nd._canonical(nd.read(path)) != nd._canonical(value):
            raise ValueError("Frozen pair evidence differs: " + path.name)
    else:
        nd.create_journal(path, value)


def launch(repo, url, *, arm, confirm=False, approved_sha=None, reason=None, demo=False):
    repo = Path(repo).resolve()
    if demo:
        from .controlled_demo import inputs as demo_inputs
        brief, intent, baseline, preflight, sha = demo_inputs(repo)
    else:
        brief, intent, baseline, preflight, sha = inputs(repo)
    if arm not in ("baseline", "candidate"):
        raise ValueError("Choose baseline or candidate")
    margins = {name: controlled_pair_margin(
        evidence["production_review"]["score_review"]["metrics"]["score_seconds"],
        brief["duration_seconds"]) for name, evidence in preflight["arms"].items()}
    if not confirm:
        if approved_sha is not None or reason is not None:
            raise ValueError("Approval requires --confirm-run")
        print("Pair preflight SHA-256:", sha)
        for name, margin in margins.items():
            print("Duration margin:", name, json.dumps(margin, sort_keys=True))
        print("Plan only:", arm, "| no Studio calls or writes")
        return 0
    if approved_sha != sha:
        raise ValueError("Exact preflight SHA-256 approval required")
    if arm == "candidate":
        if not isinstance(reason, str) or not reason.strip() or len(reason) > 1000:
            raise ValueError("Candidate requires a separate baseline listening rationale")
    elif reason is not None:
        raise ValueError("Candidate rationale only applies to candidate")
    drafts = repo/"results/drafts"
    key = preflight["brief_sha256"]
    root = drafts/("controlled-pair-"+key)
    with lock(drafts/".active", context={"stage": "controlled_pair", "arm": arm, "root": root.relative_to(repo).as_posix()}):
        if any(p.exists() or p.is_symlink() for p in (drafts/key, drafts/("artist-"+key))):
            raise ValueError("Brief already used by a draft; no fresh pair")
        for p in (root, root/"baseline", root/"candidate"):
            if p.is_symlink():
                raise ValueError("Unexpected pair symlink")
        # Do not retroactively change frozen manifests or known native journals.
        # Refuse a fresh submission on insufficient planning reserve, even if the
        # old score-only preflight passes. No automatic cap/tempo edit.
        if (not (root/arm/"draft/journal_song.json").is_file()
                and any(m["status"] != "margin_met" for m in margins.values())):
            raise ValueError("Controlled pair duration margin insufficient; no new song authorized. "
                             "Review a separately preregistered plan; do not replay a stopped experiment.")
        manifest = {"schema": SCHEMA, "preflight_sha256": sha,
                    "brief_sha256": key, "intent_sha256": preflight["intent_sha256"],
                    "arms": preflight["arms"], "budget": preflight["proposed_budget"]}
        if root.exists():
            if nd._canonical(nd.read(root/"manifest.json")) != nd._canonical(manifest):
                raise ValueError("Existing pair differs; never start another pair with this brief")
        else:
            if arm != "baseline":
                raise ValueError("Complete baseline first")
            root.mkdir(parents=True, exist_ok=False)
            nd.create_journal(root/"manifest.json", manifest)
        scores = {"baseline": baseline, "candidate": preflight["candidate_abc"]}
        config = None
        if arm == "candidate":
            previous = root/"baseline"
            if not (previous/"completed.json").is_file():
                raise ValueError("Complete baseline first")
            retained = _snapshot(previous/"draft", brief, intent, baseline, preflight["arms"]["baseline"])
            if nd.read(previous/"completed.json") != retained:
                raise ValueError("Baseline completed evidence changed")
            if retained["duration_cap_screen_pass"] is not True or (retained["native_completion"] or {}).get("status") != "not_flagged":
                raise ValueError("Baseline duration/completion unresolved; stop pair")
            config = retained["configuration"]
        folder = root/arm
        folder.mkdir(exist_ok=True)
        _immutable(folder/"approval.json", {"preflight_sha256": sha, "arm": arm,
                   "baseline_listening_rationale": reason,
                   "baseline_receipt_sha256": nd._sha(root/"baseline/completed.json") if arm == "candidate" else None})
        draft = folder/"draft"
        if draft.is_symlink():
            raise ValueError("Unexpected pair draft symlink")
        completed = folder/"completed.json"
        if completed.exists():
            result = _snapshot(draft, brief, intent, scores[arm], preflight["arms"][arm], config)
            if nd.read(completed) != result:
                raise ValueError("Completed arm evidence changed")
        else:
            nd.execute(brief, draft, url, abc=scores[arm], artist=intent, expected_configuration=config)
            result = _snapshot(draft, brief, intent, scores[arm], preflight["arms"][arm], config)
            if arm == "candidate":
                if any(result[k] == retained[k] for k in ("job_id", "song_id")):
                    raise ValueError("Candidate reused baseline native identity")
            _immutable(completed, result)
        print("Arm:", arm, "| completed, listening verdict pending")
        print("Audio:", result["audio"])
        print("Receipt:", completed)
        print("No automatic selection, further render or release.")
    return 0
