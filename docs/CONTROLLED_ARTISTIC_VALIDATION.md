# Controlled artistic validation (C7 preflight)

The first C7 experiment is a proposed single score intervention, not a rerun of the previous reviewed/direct-native comparison (which retained the same composition). It tests whether one C4/C5 justified, same-pitch note subdivision improves an intended phrase without harming the rest of the song. It does not test the complete autonomous workflow, all C1–C6 changes, or general musical superiority. A one-note change may be inaudible or undesirable. Do not choose an artificial edit just to run an experiment.

## Bundled original experiment — Porch Light

The repository-authored public research fixture is in examples/controlled-artistic-demo. It is not a private operator song. English acoustic folk-soul, D minor, 80 BPM, 32 bars, 96-second score clock, 105-second generation cap, seed 731. Verse/chorus/verse/chorus. The proposed single intervention is A16 to A8A8 at the end of the first bar, under the section-aggregate one-attack-per-syllable hypothesis (31 to 32 attacks in verse one). This does not establish which word the note carries or that the split sounds better. Other sections, exact lyrics, meter, chords, instrumentation notes and style stay unchanged; the repeated chorus is deliberate. Both arms pass the same offline rubric before any render.

Plan-only, without replacing any local private files:

```powershell
.\draft.cmd --controlled-pair baseline --pair-demo
```

This recomputes the bundled preflight and prints its canonical JSON SHA-256 (unlike the private-file route, which hashes the exact preflight file bytes). No Studio calls or pair writes. Only after the operator approves the exact demo hash and budget:

```powershell
.\draft.cmd --controlled-pair baseline --pair-demo --approve-preflight SHA256 --confirm-run
```

Listen to the baseline first; only if a concrete concern justifies testing the candidate, separately approve it with:

```powershell
.\draft.cmd --controlled-pair candidate --pair-demo --approve-preflight SHA256 --candidate-reason "Actual listening rationale" --confirm-run
```

Historical commands for the first fixture; CI subsequently passed and its baseline was attempted. Do not rerun it or start its candidate. See the incident and prospective duration screen below. The demo is a narrow controlled score study, not a natural-language-to-song quality benchmark.

## Offline preregistration

Use a fresh, original, meaningful English song brief and native-format baseline score, not the retained reference or historical test songs. The brief and artistic intent follow [artistic runner](ARTISTIC_RUN.md); select explicit_score, no follow_lyrics, and the existing per-arm budget of zero score jobs, one song and one ASR. Prepare an explicit [C5 revision plan](INTENT_REVISION_PREVIEW.md) with matching score and lyric text hashes and a meaningful unmet target check. All inputs remain local. From the repository root:

```powershell
py -3 -m yue2_music_director.cli artistic-preflight local/score.abc --brief local/brief.json --intent local/intent.json --plan local/revision-plan.json --out local/c7-preflight.json
```

The preflight recomputes C5 rather than trusting a report's candidate string. Both arms must pass the existing artistic score review under the identical brief and intent. It freezes brief/intent fingerprints, exact score/request hashes, and a common request hash without ABC. Only ABC may differ: lyrics, style, title, seed and LM seed, duration cap, route, adapters, companion and other explicit request fields are identical. A failed gate withholds the candidate. The result contains private score and intent evidence: keep it local and Git-ignored. Inputs are immutable; use an unused output path.

A pair_proposed_offline status is neither authorization nor readiness for synthesis. Native MIDI, effective model/engine settings, actual host configuration, and a live pair execution contract are not verified. Existing artist launcher roots are keyed by brief hash and reject a different score under the same brief. Do not run that launcher twice with changed score, manipulate a historical root, or change the brief to bypass the collision.

## Separately authorized execution gate

The opt-in paired runner reuses the existing native draft transaction, with a brief-keyed pair root, independently journaled baseline/candidate subfolders, shared draft mutex, exact preflight file SHA-256 approval and per-arm immutable approval and completion receipts. It recomputes C7 preflight from local inputs before every invocation. Candidate requires a verified completed baseline, a separate explicit listening rationale and no baseline duration/completion block. Candidate uses the baseline's retained effective reference configuration, and native draft verifies equality before a new submission. No changes to settings, extra score jobs, MOSS or provider calls. Maximum one baseline and at most one candidate, one local ASR per arm. Never delete journals or change the preflight, brief, seed or rationale to bypass a stopped run. An ambiguous or terminal submission is not retried; the native transaction may resume a known incomplete job. Completed arms reverify frozen evidence without calling Studio.

From the repository root (after generating the local preflight above), plan-only:

```powershell
.\draft.cmd --controlled-pair baseline
```

The command prints the exact preflight SHA-256, makes no Studio calls and writes no pair files (the launcher may write its TXT transcript). Only after approving that specific preflight and one native song plus one ASR:

```powershell
.\draft.cmd --controlled-pair baseline --approve-preflight SHA256 --confirm-run
```

Listen to the baseline before separately approving a candidate. Do not run a candidate if the change is no longer warranted.

```powershell
.\draft.cmd --controlled-pair candidate --approve-preflight SHA256 --candidate-reason "Actual listening rationale" --confirm-run
```

Use the identical approval command to resume a known incomplete arm, preserving all journals; changing the rationale is refused. Completion receipts under results/drafts/controlled-pair-BRIEF_HASH/ bind request, audio, configuration and native/ASR artifact hashes. Logs are results/draft-output.txt. Existing standard draft/artist roots for the brief are refused; this is a per-pair guard, not a global deduplication system across all historical workflows. Keep inputs and receipts private. Do not treat preflight or the test suite as live validation. The runner does not implement blind listening or automated loudness matching; use the protocol below.

## Listening and decision protocol

Before any render, freeze the target phrase/section, expected audible benefit, preserved hook/sections and lyric text, and mandatory checks. For each completed arm record exact request/configuration/score/audio identities, job and recognition receipts, actual costs and any divergences. Stop the comparison if actual conditioning or effective configuration is mismatched or unknown. Preserve original audio bytes.

A neutral helper can assign randomized A/B labels, keep the mapping from the listener until ratings are committed, and provide separate playback copies or gain settings matched to integrated loudness with adequate peak headroom; log exact gain and matching limitations. No EQ, compression, clipping repair or other processing in this comparison. If matching/blinding is not practicable, record that fact and do not call it blinded or level-matched. Avoid revealing technical/ASR/critic observations before human judgment. Record A/B/tie/uncertain/not assessed separately for target intent, lyric delivery, overall musical preference and protected material, with notes and exact audio identities. Keep technical pass/review and ASR disagreement as separate evidence, not votes.

Prefer baseline on tie, uncertainty, unassessed required item or regression; only suggest candidate for human review if target and overall listening support it, no protected/mandatory regression, and technical/identity gates are satisfied. No automatic release decision or selection from model captions. Record disagreements and limitations, reveal labels after the ratings, and retain both originals. An inconclusive pair is a valid result. C6 item-level real calibration remains open until actual local annotations are collected; no claim from synthetic fixtures.

Current status: preflight PR #187 merged at a810d29 after [exact-head CI #1257](https://github.com/el-utama/yue2-music-director/actions/runs/46334434758): 529 tests per OS (one Ubuntu skip), all four new tests passed. Paired execution PR #188 merged at 2a1fed7 after [exact-head CI #1258](https://github.com/el-utama/yue2-music-director/actions/runs/46338113811): 534 tests per OS (one Ubuntu skip), all five new mocked tests passed. Bundled demo candidate and actual fixture checks pending CI. No live native calls, audio creation, listening results or measured costs. Actual local execution and listening require separate explicit authorization; one pair is not a multi-genre benchmark.

2026-11-30: [initial demo CI #1259](https://github.com/el-utama/yue2-music-director/actions/runs/46339677160) failed both OS with two demo preflight errors (536 tests, one Ubuntu skip). Source audit found the eight-bar paired voice groups violate the native local layout maximum of four. Split each group into two four-bar groups without repeating section labels or changing note/chord tokens, lyrics or intent. Added nested rejection diagnostics. Corrected exact-head CI pending; do not generate audio yet.

### First live C7 baseline — stopped, 2026-11-30

PR #189 corrected fixture merged at 590bfad after [CI #1263](https://github.com/el-utama/yue2-music-director/actions/runs/46340274893): 536 tests per OS (one Ubuntu skip). Windows operator plan-only passed with the same locally printed hash as Windows CI. One explicitly authorized baseline song completed, native MIDI and saved score/lyric conditioning verified. Native completion was cut_short (length), with actual FLAC duration 104.998667 seconds against the 105-second cap and 96-second score clock. One local Whisper recognition was submitted and received; no candidate, no additional inference. Pair halted at identity mismatch: original completed journal and acoustic SHA agreed; ASR submission and response agreed on a different SHA. The supplied final FLAC matched the ASR hash and contained an embedded PNG. Native covers_and_karaoke was observed active between acoustic measurement and recognition. This establishes a file-byte identity transition, not original/current waveform equivalence or proof that the cover was the only change. Preserve the original journals and ASR result; do not rerun either arm or modify historical receipts. This is an inconclusive artistic experiment and a technical failure, not a negative finding about the note subdivision.

R01/R03/R08/R09: candidate preventive fix waits for stable native idle after song completion and before first frozen audio identity; verifies the existing identity after the pre-ASR idle barrier, and binds capture to that expected hash, rechecking before submission. A late change stops instead of spending the ASR budget on different bytes. Existing completed identities are not rebased, and no new recovery authority is granted. Mocked regression tests, exact-head CI pending; not a live race-free guarantee. Native completion length, explicit score-clock/cap margin planning and reliable offline inspection of the stopped baseline remain separate follow-up issues. Do not change the frozen brief or authorize another render to bypass the failed experiment. C6 actual item calibration and R01–R14 product acceptance remain open.

### Prospective C7 duration screen (candidate)

The first live baseline exhausted its 105-second cap with a 96-second written score (9 seconds available). The existing duration-fit continuation only handles a duration-only **score-clock overrun**, with a legacy three-second reserve and bounded tempo edit. It cannot establish acoustic completion for a score already below its cap.

For new C7 submissions only, require a conservative planning reserve of max(15 seconds, ceil(20% of the written score clock)). Both arms must satisfy it. The plan-only launcher displays the score clock, actual available margin, policy reserve, minimum cap under this policy and whether that cap is within the supported 30–240-second brief range. For the original study this gives 96 + 20 = 116 seconds; 105 is insufficient. This is a deliberately provisional engineering policy, not a calibrated prediction, guarantee of completion, or authorization to raise the cap. One observed failure does not determine a universal reserve. No automatic tempo, structure, lyrics, seed or cap edits. Existing frozen preflights/manifests and legacy tempo-fit continuation unchanged. Known journal recovery remains subject to original identity gates; do not resume the stopped C7 baseline or create a candidate from it. A later fresh experiment requires separate preregistration and authorization, with a meaningful arrangement and sufficient duration. If a requested cap is fixed, reconsider the form or negotiate it rather than force a tempo change.

Initial preventive-fix CI [#1264](https://github.com/el-utama/yue2-music-director/actions/runs/46345536397) failed on both OS: three fixture failures (missing new expected_audio_sha argument in an integration mock and non-loopback test endpoint in two new tests). Corrected fixtures; added prospective margin regression checks. Exact-head CI pending. No new native or ASR calls. 

### Retained baseline incident inspection (candidate)

PR #190 merged at 58283b3 after [exact-head CI #1272](https://github.com/el-utama/yue2-music-director/actions/runs/46348773280), Windows 541/541 and Ubuntu 540 passed/1 skip; five new regression tests passed. Pinned FFmpeg setup passed. This verifies the preventive guards in CI only; no new live validation.

A read-only diagnostic now locates exactly one existing C7 baseline by the previously approved preflight hash, without recomputing historical preflight or accessing Studio:

```powershell
.\draft.cmd --inspect-pair SHA256
```

Replace SHA256 with the exact original approval hash. The output (including the launcher's normal results/draft-output.txt transcript) separates journal/acoustic identity and validated saved ASR receipt identity. English text disagreement counts are available only if the saved submission, receipt and validated-response marker agree and response bytes match the marker. Counts refer to the ASR's recorded file identity, not a verified sung transcript or the original journal waveform. No audio bytes rehashed, no receipt recovery, no historical report replacement, no new inference. Missing native completion report stays unknown in the diagnostic even if the operator transcript separately recorded cut_short. A completed job is not proof of musical completion. No lyrics or local audio paths emitted by the diagnostic. This command cannot authorize a candidate. Exact-head CI pending, then one existing-host offline inspection is required for the stopped study. Do not rerender or repeat ASR. R01/R03/R08/R09 remain open for live quality validation.

### Frozen Porch Light composition audit — 2026-11-30

Notation/text observations, not listening results: the verse is predominantly quarter-note attacks, with limited rhythmic variation. The refrain rises in register and both choruses are intentionally identical; repetition is not inherently a defect. The verse-one aggregate is 31 attacks against 32 minimum dictionary syllables. Under an explicitly hypothetical equal two-bar phrase grouping, the chorus attack counts are 6/7/7/6 against line syllable counts 5/8/7/6; equal section totals can conceal phrase-level redistribution. This is not verified native word-to-note alignment. At 80 BPM the final vocal eighth-note rest is 0.375 seconds and the Ins voice plays through the final bar; no separate written outro. This does not establish the cause of native truncation. Verse imagery is concrete; the refrain's language is comparatively generic (editorial assessment). Actual singing, musical naturalness and ending perception are unassessed.

Next design gate after retained incident inspection: for a separately preregistered fresh study, articulate line/phrase rhythmic hypotheses with explicit scope, breathing space, emotional development and intentional vocal/instrumental resolution; strengthen narrative/hook without automatically rejecting deliberate repetition. Do not impose one-attack-per-syllable as a universal rule, invent note-to-word alignment, or edit the frozen Porch Light brief/score. Maintain provisional duration reserve and human listening gate. No candidate or new inference authorized. See [audit discussion](https://github.com/el-utama/yue2-music-director/pull/191#issuecomment-7270659114).

Inspector implementation passed [CI #1273](https://github.com/el-utama/yue2-music-director/actions/runs/46366165600) on head e856bb9: Windows 545/545, Ubuntu 544 passed/1 skip; all four inspector tests passed. This is mocked/offline software validation, not live operator inspection. Documentation-only follow-up requires exact-head CI before merge.

### Existing Windows retained incident acceptance — 2026-11-30

PR #191 merged at 875e2d4 after [CI #1275](https://github.com/el-utama/yue2-music-director/actions/runs/46367953644), Windows 545/545 and Ubuntu 544 passed/1 skip. Operator fast-forwarded to that commit (nonfatal commit-graph maintenance errors also appeared) and ran the exact retained preflight inspector. Exit 0, diagnostic_only, zero Studio calls, new songs or recognition calls. Existing-host offline inspector acceptance passed; do not repeat this check for the same milestone.

Acoustic evidence matches the original completed journal: 104.998667 s against 105 s cap, -0.22 dBTP, -16.34 LUFS. Validated saved ASR response matches its separate submission identity, not the original journal. Reference 108 words, ASR 104 words, 3 insertions, 7 deletions, 5 substitutions: text disagreement 15/108 (13.89%). No human verification or original/current waveform equivalence. Native job status completed but native_completion null in retained report; earlier operator transcript recorded cut_short length. Do not reconstruct a missing completion record retroactively or use these counts as a pronunciation or musical quality result. Candidate not authorized; artistic acceptance false. The stopped pair is closed as inconclusive for the intervention.

Prospective evidence fix: persist native-completion.json immediately after verified native job/song completion classification, before downstream acoustic/ASR work; bind to job, song, brief and request identities, reject differing retained evidence on resume, and inspect it independently of a final report. Older incomplete runs without it remain unknown. This is native job evidence, not a waveform hash or acceptance receipt. Regression checks cover downstream failure/resume and mismatched identity. Exact-head CI pending; no new inference. Next creative gate is an explicit phrase/ending design contract for a separate fresh study, followed by offline preflight and separate operator approval, not an automatic repeat of Porch Light. R01/R03/R08/R09 live creative quality and R01–R14 overall acceptance remain open.
