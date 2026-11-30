"""Read-only C7 baseline incident evidence; never a recovery or acceptance path."""
import math
import re
from pathlib import Path

from . import native_draft as nd
from .artistic_pair import SCHEMA
from .native_recognition import _recognition
from .lyric_fidelity import compare_lyrics


def _hex(value):
    return isinstance(value, str) and re.fullmatch(r"[0-9a-f]{64}", value) is not None


def _read(path, optional=False):
    if path.is_symlink() or not path.is_file():
        if optional and not path.exists() and not path.is_symlink():
            return None
        raise ValueError("Missing or unsafe retained evidence: " + path.name)
    if path.stat().st_size > 8_000_000:
        raise ValueError("Retained evidence exceeds size limit: " + path.name)
    value = nd.read(path)
    if not isinstance(value, dict):
        raise ValueError("Invalid retained evidence: " + path.name)
    return value


def inspect(repo, preflight_sha):
    """Inspect exactly one frozen baseline by its existing approval hash.

    No current preflight recomputation, Studio access, report creation,
    waveform equivalence assertion, or use as a completed-arm receipt.
    """
    if not _hex(preflight_sha):
        raise ValueError("Exact retained preflight SHA-256 required")
    drafts = Path(repo).resolve()/"results/drafts"
    matches = []
    for root in drafts.glob("controlled-pair-*"):
        if root.is_symlink() or not root.is_dir():
            continue
        manifest = _read(root/"manifest.json", optional=True)
        if manifest and manifest.get("preflight_sha256") == preflight_sha:
            matches.append((root, manifest))
    if len(matches) != 1:
        raise ValueError("Expected one retained pair for that preflight SHA-256")
    root, manifest = matches[0]
    arm = root/"baseline"
    draft = arm/"draft"
    rec = draft/"recognition"
    if any(p.is_symlink() for p in (arm, draft, rec)):
        raise ValueError("Unexpected retained evidence symlink")
    approval = _read(arm/"approval.json")
    brief = _read(draft/"brief.json")
    request = _read(draft/"request.json")
    journal = _read(draft/"journal_song.json")
    expected = manifest["arms"]["baseline"]
    brief_sha = nd.digest(nd._canonical(brief))
    req_sha = nd.digest(nd._canonical(request))
    if (manifest.get("schema") != SCHEMA or root.name != "controlled-pair-"+brief_sha
            or manifest.get("brief_sha256") != brief_sha
            or approval != {"preflight_sha256":preflight_sha, "arm":"baseline",
                            "baseline_listening_rationale":None, "baseline_receipt_sha256":None}
            or journal.get("brief_sha256") != brief_sha
            or journal.get("request_sha256") != req_sha
            or expected.get("request_sha256") != req_sha
            or not isinstance(request.get("abc"), str)
            or expected.get("score_sha256") != nd.digest(request["abc"].encode("utf-8"))
            or request != {**nd.request_for(brief), "abc":request["abc"]}):
        raise ValueError("Retained baseline request or approval identity differs")
    result = {"schema":"controlled-pair-incident-v1", "preflight_sha256":preflight_sha,
              "journal_state":journal.get("state"), "native_completion":None,
              "journal_audio_sha256":journal.get("audio_sha256"),
              "acoustic":None, "recognition":None, "reasons":[],
              "current_audio_rehashed":False, "original_waveform_equivalence_verified":False,
              "studio_calls":0, "new_song_jobs":0, "new_recognition_calls":0,
              "candidate_authorized":False, "artistic_acceptance":False,
              "limits":["Recorded evidence only; not a completed-arm receipt.",
                        "ASR disagreement is not verified singing or pronunciation.",
                        "No waveform equivalence, naturalness or listening verdict."]}
    reasons = result["reasons"]
    if journal.get("state") != "COMPLETED" or not _hex(journal.get("audio_sha256")):
        reasons.append("native_completion_journal_unavailable")
    job = _read(draft/"latest-job-status.json", optional=True)
    if job is not None:
        # Compact job status is not the library completion classifier.
        result["native_job_status"] = job.get("status")
    report = _read(draft/"report.json", optional=True)
    if report is not None:
        if any(report.get(k) != journal.get(k) for k in
               ("brief_sha256","request_sha256","job_id","song_id","audio_sha256")):
            raise ValueError("Retained report identity differs")
        result["native_completion"] = report.get("native_completion")
    native = _read(draft/"native-completion.json", optional=True)
    if native is not None:
        if (native.get("schema") != "native-completion-evidence-v1"
                or journal.get("state") != "COMPLETED"
                or any(not isinstance(journal.get(k), str) or not journal[k]
                       or native.get(k) != journal[k]
                       for k in ("brief_sha256","request_sha256","job_id","song_id"))
                or not isinstance(native.get("native_completion"), dict)
                or native["native_completion"].get("status") not in
                   ("not_flagged","cut_short","truncated_reason_unknown","unknown")
                or native["native_completion"].get("musical_completion_verified") is not False
                or report is not None and result["native_completion"] != native["native_completion"]):
            raise ValueError("Retained native completion evidence differs")
        result["native_completion"] = native["native_completion"]
    if result["native_completion"] is None:
        reasons.append("native_completion_not_persisted_in_report")
    elif result["native_completion"].get("status") != "not_flagged":
        reasons.append("native_completion_unresolved")
    acoustic = _read(draft/"acoustic.json", optional=True)
    if acoustic is not None:
        duration = acoustic.get("duration_seconds")
        peak = acoustic.get("true_peak_dbtp")
        result["acoustic"] = {"audio_sha256":acoustic.get("sha256"),
            "matches_journal":_hex(journal.get("audio_sha256")) and acoustic.get("sha256")==journal.get("audio_sha256"),
            "duration_seconds":duration, "cap_seconds":brief["duration_seconds"],
            "true_peak_dbtp":peak, "integrated_lufs":acoustic.get("integrated_lufs")}
        if not result["acoustic"]["matches_journal"]:
            reasons.append("acoustic_journal_identity_mismatch")
        if type(duration) in (int,float) and math.isfinite(duration):
            result["acoustic"]["seconds_below_cap"] = brief["duration_seconds"]-duration
        else:
            reasons.append("acoustic_duration_unavailable")
    else:
        reasons.append("acoustic_unavailable")
    sub = _read(rec/"submission.json", optional=True)
    receipt = _read(rec/"receipt.json", optional=True)
    marker = _read(rec/"validated-response.json", optional=True)
    raw = _read(rec/"recognition.json", optional=True)
    if all(v is not None for v in (sub, receipt, marker, raw)):
        sha = sub.get("audio_sha256")
        validated = (_hex(sha) and sub.get("state")=="SUBMITTING"
            and sub.get("provider")=="whisper" and sub.get("language_requested")==brief["language"]
            and receipt == {"state":"RESPONSE_RECEIVED","audio_sha256":sha,"human_verified":False}
            and marker == {"schema":"validated-recognition-v1","audio_sha256":sha,
                           "submission_sha256":nd._sha(rec/"submission.json"),
                           "response_sha256":nd._sha(rec/"recognition.json")})
        result["recognition"] = {"audio_sha256":sha,"validated_saved_response":validated,
                                 "matches_journal":_hex(sha) and sha==journal.get("audio_sha256"),
                                 "human_verified":False, "text_screen":None}
        if not validated:
            reasons.append("recognition_evidence_unverified")
        else:
            if not result["recognition"]["matches_journal"]:
                reasons.append("recognition_journal_identity_mismatch")
            # Only compare text on the ASR's own recorded identity. Do not
            # assign the result to the original journal audio.
            if brief["language"] == "en":
                try:
                    counts = compare_lyrics(brief["lyrics"],_recognition(raw))
                except ValueError:
                    reasons.append("recognition_text_unassessable")
                else:
                    result["recognition"]["text_screen"] = {
                        k:v for k,v in counts.items() if k not in ("edits","warnings","word_error_rate")}
                    result["recognition"]["text_screen"]["asr_reference_disagreement_rate"] = counts["word_error_rate"]
            else:
                reasons.append("recognition_text_language_not_supported_here")
    else:
        reasons.append("recognition_evidence_incomplete")
    result["status"] = "diagnostic_only"
    return result
