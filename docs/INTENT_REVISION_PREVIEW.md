# Bounded intent revision preview (C5 pilot)

This opt-in offline command combines the [explicit score intent rubric](INTENT_RUBRIC.md) and [bounded lyric-fit preview](LYRIC_FIT_PREVIEW.md). It is a caller-authored plan, not automatic extraction from a brief or an autonomous Composer revision. No production integration, extra hosted calls, native jobs, render or artistic acceptance.

Prepare a local JSON plan with schema `intent-revision-plan-v1` and exactly these fields:

| Field | Meaning |
|---|---|
| schema | intent-revision-plan-v1 |
| parent_score_sha256 | Exact SHA-256 of the UTF-8 decoded ABC text, including its line endings |
| lyrics_sha256 | SHA-256 of UTF-8 decoded lyric text, with optional leading BOM removed, preserving line endings |
| language | Explicit lyric language; only en is assessable |
| target_section | One normalized occurrence, e.g. verse#1 |
| protected_sections | Array of existing normalized occurrences, excluding target |
| rubric | Existing score-intent-rubric-v1 object; use actual caller-approved checks |
| constraints | Existing score-review constraint mapping, or null |
| max_seconds | Existing score-clock cap, or null |

Text hashes can be taken from a C4 preview for the identical inputs. Do not reuse a plan after changing the baseline or lyrics. Score checks stay at the score stage; deferred vocal delivery, phonetic alignment and acoustic arrangement are audio-stage items; lyric meaning, harmonic function and human preference are human-stage items in this pilot. These are evidence domains, not automatic evaluators.

```powershell
py -3 -m yue2_music_director.cli intent-revision-preview local/song.abc --lyrics local/lyrics.txt --plan local/revision-plan.json --out results/revision-preview.json
```

The command verifies both parent fingerprints and target/protected identities, freshly evaluates the existing rubric and constraints on the baseline, and only attempts the C4 one-note subdivision when a score check touching the target is known unmet. The C4 guard preserves every other event, all instruments, grid, chords and lyrics; protection is not limited to the named protected sections. It evaluates the same rubric and constraints again. It withholds candidate ABC if any mandatory item remains unmet or unknown (including deferred mandatory items), any met item becomes unmet/unknown, any known unmet item becomes unknown, a new score-review soft flag appears, the candidate score is blocked, or no target score check becomes met. It does not average away hard requirements. A status transition is a conservative rule, not a calibrated quality delta; numeric movement within the same status is still visible. An unchanged unknown preference remains unresolved, not accepted.

The report stores the canonical plan hash, parent and lyric hashes, baseline/candidate evidence and item transitions with evidence stage, status and observed values. A surviving candidate is marked candidate_for_review only, not applied or approved; otherwise retain_baseline. There is no retry or search for alternatives. All input files remain untouched, report path must be new, and the JSON may contain private score data. Keep it local and Git-ignored.

Frozen synthetic tests cover one resolved target, protected chorus, mandatory deferred unknown, preference regression, stale input, invalid scope, unresolved target, hard cap and no-overwrite/no-call CLI. PR #185 merged at a93800d after [exact-head CI #1255](https://github.com/el-utama/yue2-music-director/actions/runs/46331386293): 520 tests per OS, one Ubuntu skip, all five new tests passed. C4 native word/note alignment remains unavailable; no stress-to-note inference. C5 natural-language extraction and broader revision choices remain open.
