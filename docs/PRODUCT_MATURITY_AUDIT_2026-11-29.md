# Product maturity audit and development priorities — 2026-11-29

Baseline: [main 80b0242](https://github.com/el-utama/yue2-music-director/commit/80b0242b07054800f250681c46cc6a861bda6272) (PR #164); package 0.7.0a8.post3. This is a supplementary product-level assessment requested by the operator, not a replacement for the [reproducible readiness audit](READINESS_AUDIT_2026-11-29.md), [active roadmap](AUTONOMOUS_MUSIC_DIRECTOR_ROADMAP.md), or [requirements register](../PROJECT_MEMORY.md).

## Verdict

Functional local alpha. Engineering maturity exceeds demonstrated musical maturity. Draft export and supervised native production work on the reference host; routine autonomous production and independent artistic acceptance are not established. Do not rewrite the project or prioritize a GUI before musical quality and recovery.

## Evidence and scope

Repository source, documentation, commits, open issues/PRs and CI reviewed. The previous readiness audit reports 459 passes and one Windows DPAPI skip (460 tests) on Linux. PR #164 head 688c10c passed both Windows and Ubuntu Python 3.11 jobs ([run](https://github.com/el-utama/yue2-music-director/actions/runs/46217088693)); no separate run found for the merge commit. No new local tests, provider calls, Studio access, audio listening or GPU inference performed in this assessment. Live results below are recorded operator evidence, not independent listening. No published GitHub Release at baseline.

| Area | Maturity and remaining gap |
| --- | --- |
| Composer / Lyricist / Reviewer (R01–R03) | Implemented alpha; native engine owns melody; editorial contract is retain/stop plus rationale. Need structured actionable critique, knowledge and held-out artistic evaluation. |
| Native score / MIDI / synthesis / ASR (R01/R03/R04) | Live supervised execution; intentional chorus and phrase review defects, unvalidated phonetic alignment and expression. |
| Audio critic / Director (R01/R03) | Advisory measurements, ASR and MOSS descriptions; Director does not directly hear audio; no automatic artistic acceptance. |
| Artist memory (R05) | Versioned opt-in profiles and feedback; hosted typed schema and meaningful preference application unvalidated. |
| Finishing (R06) | Verified gain-only variant; not full mastering. |
| Export / release (R07) | Live draft sample acceptance for Single, EP, Album and Playlist; subtitle listening, final approved delivery and rights remain open. |
| Advisor / launcher / recovery (R04/R08/R09) | Existing-host read-only Advisor accepted; journals and local locks implemented; interruption and fresh-host gaps. |
| Remote service / album production (R10/R11) | Restricted audit bridge only; no production service or multi-track creative scheduling. |
| Knowledge / styles / rights (R02/R03/R13/R14) | 1,000 authored unrendered recipes, 853 metadata candidates, seven historical works (two English, five German); distinct units, not approved reference quotas. Lofi-hop 27/100, trap 26/100; 147 candidate slots missing. Rights review and usable creative evaluation remain open. |

## Immediate backlog

| Finding | Priority | Acceptance |
| --- | --- | --- |
| Intentional chorus repetition blocked | P1 | Carry exact pair-specific editorial justification into score review. Explicit repeat accepted; unapproved/conflicting repeat stopped; structural gates unchanged; old receipts replay unchanged. |
| First-line preview misses density/rests | P1 | Report syllables (where estimable), full-section duration, attacks and notated rests; block severe mismatch; no claim of word-to-note mapping or audible breathing. |
| Root-job audio identity recovery | P1 | Verified exact hash recovery; wrong hash rejected; no extra synthesis; original journal preserved. |
| ASR interruption after response | P1 | Recover validated audio-bound response without replay; ambiguous external outcome still blocked. |
| Late Studio preflight | P2 | Failed prerequisites cost zero hosted completions on new jobs; retained job recovery unaffected. |
| Final technical review propagation | P2 | Draft review reason survives finalization, including recovered audio. |
| MCP response identity | P2 | Reject mismatched JSON-RPC response IDs; cover modern and legacy negotiation. |

All seven findings remain open at this baseline. The seventh is also recorded in the earlier audit's MCP evidence row, not a newly discovered vulnerability.

The retained 182.2-second reference had accepted intro/outro and missing words inside the first Verse 1 line. Same-score replacement was rejected (open PR #163 at baseline); acoustic cause unverified. Preserve original and candidate evidence, inspect request, score, section lyric schedule and ASR before proposing another intervention. No rerender authorized.

## Proposed delivery sequence

1. Musical gate and reliability: address chorus/phrase issues first, then recovery, preflight, status and MCP validation. Offline failure injection and exact-head Windows/Linux CI. No extra inference.
2. Parallel R02/R03/R13/R14: rights-aware corpus ingestion (see [issue #117](https://github.com/el-utama/yue2-music-director/issues/117)), structured lyric/score descriptors, deduplication, source manifests, role-specific retrieval and held-out evaluation. Do not count metadata or synthetic recipes as songs.
3. Creative quality: logical specialist responsibilities (story, hook, writing, prosody, editing; form, melody, harmony, arrangement, vocal direction), structured review and bounded revision before synthesis. These are responsibilities, not a requirement for additional agents or API calls. Retain native-first ownership and version receipts.
4. Vocal and musical evaluation: benchmark independent alignment, distinguish ASR disagreement from pronunciation, calibrate phrase-level evidence and human comparisons. No universal score or unproven control claims.
5. Artist intelligence: use confirmed feedback and versioned identity; no silent inferred preference.
6. Album creation: concept, sequencing, track budgets, consistency and independent track acceptance; existing release exports are not creative scheduling.
7. Production platform: durable queue, isolated workers, private authenticated Mac/Windows access, fresh-host onboarding and distribution. No public exposure.

Proposed closed-loop workflow: user intent -> read-only preflight/budget -> role-specific retrieval and creative stages -> structured review and bounded pre-render revision -> native score/MIDI/synthesis -> independent evidence -> Director retains/recommends revision/escalates -> explicit human selection -> optional finishing/export. Revision requiring external calls needs explicit budget/permission. Keep immutable receipts and existing hard gates. Incremental changes only; package reorganization and new specialists must demonstrate a gap and acceptance tests.

## Proposed local single-song beta gate

- [ ] Chorus/phrase gate corrected and tested.
- [ ] Root-job and ASR recovery proven under injected interruption.
- [ ] Preflight and final status consistent.
- [x] Native generation executed on reference host (supervised, not independent artistic acceptance).
- [x] Draft exporter live sample acceptance (not full release).
- [ ] Rights-cleared usable corpus and retrieval with evaluated effect.
- [ ] Independent briefs evaluated for lyric and composition quality.
- [ ] Human vocal fidelity/naturalness and musical assessment.
- [ ] Fresh Windows install verified end-to-end.
- [ ] Full release CI matrix on exact beta candidate.

These are proposed criteria, not an overall percentage or operator-approved replacement for R01–R14. Update the requirements register and relevant guides with actual implementation and validation evidence; never mark an untested item complete.
