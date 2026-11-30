# Controlled artistic validation (C7 preflight)

The first C7 experiment is a proposed single score intervention, not a rerun of the previous reviewed/direct-native comparison (which retained the same composition). It tests whether one C4/C5 justified, same-pitch note subdivision improves an intended phrase without harming the rest of the song. It does not test the complete autonomous workflow, all C1–C6 changes, or general musical superiority. A one-note change may be inaudible or undesirable. Do not choose an artificial edit just to run an experiment.

## Offline preregistration

Use a fresh, original, meaningful English song brief and native-format baseline score, not the retained reference or historical test songs. The brief and artistic intent follow [artistic runner](ARTISTIC_RUN.md); select explicit_score, no follow_lyrics, and the existing per-arm budget of zero score jobs, one song and one ASR. Prepare an explicit [C5 revision plan](INTENT_REVISION_PREVIEW.md) with matching score and lyric text hashes and a meaningful unmet target check. All inputs remain local. From the repository root:

```powershell
py -3 -m yue2_music_director.cli artistic-preflight local/score.abc --brief local/brief.json --intent local/intent.json --plan local/revision-plan.json --out results/c7-preflight.json
```

The preflight recomputes C5 rather than trusting a report's candidate string. Both arms must pass the existing artistic score review under the identical brief and intent. It freezes brief/intent fingerprints, exact score/request hashes, and a common request hash without ABC. Only ABC may differ: lyrics, style, title, seed and LM seed, duration cap, route, adapters, companion and other explicit request fields are identical. A failed gate withholds the candidate. The result contains private score and intent evidence: keep it local and Git-ignored. Inputs are immutable; use an unused output path.

A pair_proposed_offline status is neither authorization nor readiness for synthesis. Native MIDI, effective model/engine settings, actual host configuration, and a live pair execution contract are not verified. Existing artist launcher roots are keyed by brief hash and reject a different score under the same brief. Do not run that launcher twice with changed score, manipulate a historical root, or change the brief to bypass the collision.

## Future authorized execution gate

Only after separate explicit operator approval of the exact preflight and budget, build/use a reviewed pair executor with independent immutable baseline and candidate roots, shared existing native lock, frozen per-arm requests, exact effective configuration equality checked before each new submission, native MIDI checks, saved conditioning verification and the existing durable song/ASR journals. Reuse the native draft transaction instead of building a second synthesis pipeline. Maximum proposed budget: zero new score jobs, one fresh baseline song plus at most one candidate, one local ASR per completed arm, zero new hosted/MOSS calls. A terminal failure or ambiguous submission stops; never delete journals, change seed or model, rerender an arm, or start an extra candidate. Candidate execution is optional and should stop if baseline evidence makes the intervention irrelevant. Existing private reference, audio, exports and approvals remain unchanged. The preflight does not implement or invoke this executor.

## Listening and decision protocol

Before any render, freeze the target phrase/section, expected audible benefit, preserved hook/sections and lyric text, and mandatory checks. For each completed arm record exact request/configuration/score/audio identities, job and recognition receipts, actual costs and any divergences. Stop the comparison if actual conditioning or effective configuration is mismatched or unknown. Preserve original audio bytes.

A neutral helper can assign randomized A/B labels, keep the mapping from the listener until ratings are committed, and provide separate playback copies or gain settings matched to integrated loudness with adequate peak headroom; log exact gain and matching limitations. No EQ, compression, clipping repair or other processing in this comparison. If matching/blinding is not practicable, record that fact and do not call it blinded or level-matched. Avoid revealing technical/ASR/critic observations before human judgment. Record A/B/tie/uncertain/not assessed separately for target intent, lyric delivery, overall musical preference and protected material, with notes and exact audio identities. Keep technical pass/review and ASR disagreement as separate evidence, not votes.

Prefer baseline on tie, uncertainty, unassessed required item or regression; only suggest candidate for human review if target and overall listening support it, no protected/mandatory regression, and technical/identity gates are satisfied. No automatic release decision or selection from model captions. Record disagreements and limitations, reveal labels after the ratings, and retain both originals. An inconclusive pair is a valid result. C6 item-level real calibration remains open until actual local annotations are collected; no claim from synthetic fixtures.

Current status: preflight implementation and synthetic tests only, exact-head CI pending. No live native calls, audio creation, listening results or measured costs. Later execution and actual local listening require a separately authorized test; one pair is not a multi-genre benchmark.
