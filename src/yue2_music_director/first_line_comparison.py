"""One controlled rendition with a two-phrase replacement for Verse 1's first line."""
import argparse
import json
from pathlib import Path
import re
import sys

from . import artist_run, listening_director as ld, native_draft as nd, retained_source
from .mcp import MCPError, configured_endpoint
from .prosody import SECTION, parse_lyrics, estimate_syllables


def revised_lyrics(lyrics, phrases):
    if (len(phrases) != 2 or any(not phrase.strip() or len(phrase) > 200
            or phrase != phrase.strip() or len(phrase.splitlines()) != 1
            or "[" in phrase or "]" in phrase for phrase in phrases)):
        raise ValueError("Supply two plain, nonempty lyric phrases")
    first = next((section for section in parse_lyrics(lyrics) if section["lines"]), None)
    if first is None or first["name"] != "verse" or first["occurrence"] != 1:
        raise ValueError("The first sung section must be Verse 1")
    lines = lyrics.splitlines(keepends=True)
    index = next(i for i, line in enumerate(lines) if line.strip() and not SECTION.fullmatch(line.strip()))
    original = lines[index].rstrip("\r\n")
    if original.strip() != first["lines"][0]:
        raise ValueError("Could not locate the exact first line of Verse 1")
    newline = lines[index][len(original):]
    lines[index] = (newline or "\n").join(phrases) + newline
    return "".join(lines)


def prepare(repo, job, phrases):
    source = retained_source.load(repo, job)
    intent = source["intent"]
    if source["report"].get("generation_path") != "reviewed_native":
        raise ValueError("Comparison requires a completed reviewed-native take")
    parent = source["root"] / "production"
    draft = parent / "draft"
    original = nd.read(draft / "request.json")
    abc = original["abc"]
    brief = {**source["brief"], "lyrics": revised_lyrics(source["brief"]["lyrics"], phrases)}
    if {**nd.request_for(brief), "abc": abc} != {**original, "lyrics": brief["lyrics"]}:
        raise ValueError("Current native request differs outside lyrics")
    configuration = nd.read(parent / "journal_plan.json")["configuration"]
    if (not configuration or nd.read(draft / "journal_song.json")["reference_configuration"] != configuration
            or nd.read(draft / "artist-policy.json") != {"intent": intent, "planner_configuration": configuration}):
        raise ValueError("Retained planner and synthesis configurations differ")
    decision = artist_run.evaluate_plan(abc, brief, intent)
    if decision["decision"] != "retain":
        raise ValueError("First-line comparison did not pass score review")
    contract = {"schema": "first-line-comparison-v1", "source": source["evidence"],
                "audio_sha256": source["row"]["audio_sha256"], "brief": brief,
                "intent": intent, "score_review": decision, "configuration": configuration}
    return source, abc, contract


def phrase_evidence(brief, score_review, phrases):
    """Whole Verse 1 is an upper bound, not a word-to-note mapping."""
    row = next((r for r in score_review["metrics"]["sections"] if r["section"] == "verse#1"), None)
    if row is None:
        raise ValueError("Verse 1 score evidence unavailable")
    group = next(g for g in parse_lyrics(brief["lyrics"]) if g["name"] == "verse" and g["occurrence"] == 1)
    english = brief["language"] == "en"
    rough = [estimate_syllables(p) for p in phrases] if english else None
    total = sum(estimate_syllables(line) for line in group["lines"]) if english else None
    duration = row["duration_seconds"]
    voice = row["vocal"]
    attacks = voice["attacks"]
    # Conservative screening heuristic for extreme English text overload, not
    # a universal singing-speed limit. Use the entire section as denominator.
    per_second = total / duration if total is not None else None
    per_attack = total / attacks if total is not None and attacks else None
    severe = (per_second is not None and per_second > 8
              and (per_attack is None or per_attack > 3))
    return {"schema": "first-line-phrase-evidence-v1",
            "replacement_rough_english_syllables": rough,
            "verse_rough_english_syllables": total, "verse_duration_seconds": duration,
            "verse_vocal_attacks": attacks, "verse_notated_rest_spans": voice["rest_spans"],
            "verse_longest_notated_rest_seconds": voice["longest_rest_seconds"],
            "rough_verse_syllables_per_second": per_second,
            "rough_verse_syllables_per_attack": per_attack,
            "severe_density_mismatch": severe,
            "limits": "Whole Verse 1 only; no word-to-note alignment or acoustic breath evidence. A lyric line break adds no notated rest."}


def launch(repo, job, phrases, url, *, confirm=False, approve_audio_sha=None):
    if approve_audio_sha is not None and (not confirm or not re.fullmatch(r"[0-9a-f]{64}", approve_audio_sha)):
        raise ValueError("Audio approval requires confirmation and a full lowercase SHA-256")
    source, abc, contract = prepare(repo, job, phrases)
    root = source["root"] / "first-line-comparison"
    evidence = phrase_evidence(contract["brief"], contract["score_review"]["score_review"], phrases)
    # Preserve the historical comparison contract and recovery of submitted
    # jobs; new work must pass the density screen before creating a journal.
    blocked = evidence["severe_density_mismatch"] and not (root / "comparison.json").is_file()
    if not confirm or blocked:
        print(json.dumps({"status": "phrase_review_required" if blocked else "preview_ready",
                          "replacement": phrases, "phrase_evidence": evidence,
                          "score_seconds": contract["score_review"]["score_review"]["metrics"]["score_seconds"],
                          "song_jobs": 0, "provider_calls": 0}, ensure_ascii=True, indent=2))
        return 2 if blocked else 0
    url = configured_endpoint(url)
    if source["identity"]["studio_url"] != url:
        raise ValueError("Studio endpoint differs from the retained take")
    context = {"job": job, "root": root.relative_to(repo).as_posix(), "stage": "first_line_comparison"}
    with ld.lock(repo / "results/drafts/.active", context=context), ld.lock(repo / "results/.critic-active", context=context):
        if prepare(repo, job, phrases)[2] != contract:
            raise ValueError("Source changed after review")
        path = root / "comparison.json"
        if root.exists():
            if nd.read(path) != contract:
                raise ValueError("Retained comparison differs. Resume with the same phrases")
        else:
            if evidence["severe_density_mismatch"]:
                raise ValueError("Severe phrase density mismatch; no synthesis")
            if approve_audio_sha is not None:
                raise ValueError("Audio approval requires a completed comparison song")
            root.mkdir()
            nd.create_journal(path, contract)
        print("First-line comparison:", root, flush=True)
        print("Budget: one native song and one local lyric recognition.", flush=True)
        report = nd.execute(contract["brief"], root / "draft", url, abc=abc, artist=contract["intent"],
                            expected_configuration=contract["configuration"], approve_audio_sha=approve_audio_sha)
        if (report["song_id"] == source["report"]["song_id"]
                or nd._sha(source["audio"]) != contract["audio_sha256"]):
            raise ValueError("Source audio or song identity differs")
        seconds = report["acoustic"]["duration_seconds"]
        print(json.dumps({"status": "review_required", "audio": report["audio"], "duration_seconds": seconds,
                          "duration_pass": 0 < seconds <= contract["brief"]["duration_seconds"]}, indent=2))
        return 0 if 0 < seconds <= contract["brief"]["duration_seconds"] else 2


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, required=True)
    parser.add_argument("--url", required=True)
    parser.add_argument("--compare-first-line", metavar="JOB", required=True)
    parser.add_argument("phrases", nargs=2)
    parser.add_argument("--confirm-run", action="store_true")
    parser.add_argument("--approve-audio-sha")
    args = parser.parse_args()
    try:
        return launch(args.repo.resolve(), args.compare_first_line, args.phrases, args.url,
                      confirm=args.confirm_run, approve_audio_sha=args.approve_audio_sha)
    except (ValueError, OSError, KeyError, TypeError, MCPError) as exc:
        print("ERROR:", exc, file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
