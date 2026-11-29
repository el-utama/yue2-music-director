# Composer and intent diagnostic benchmark v1

C1 pilot: 24 frozen original synthetic cases with manually derived expected status and numeric values (pitch intervals, durations, counts and explicitly stated intent). Labels were authored after inspecting the existing implementation and before running this benchmark; they are not independent expert judgments, held-out musical data or an artistic quality metric.

Run from the repository with a new output path:

```powershell
py -3 -m yue2_music_director.cli composer-benchmark --fixture data/knowledge_bank/composer-intent-benchmark-v1.json --out results/composer-benchmark-v1.json
```

The JSON fixture contains complete ABC, lyric text, rubric, expected status/value, rationale and selected report-status expectations. Exact-copy and transposed patterns, altered rhythm/contour, deliberate repetition versus unwanted copying, register/density contrast, tied and untied attacks, internal versus leading rests, wordless voices, missing/short evidence, unsupported/invalid notation, deferred audio and duration constraints are covered. The evaluator calls the unchanged intent rubric against each input. Counts and status confusion matrix report false-positive and false-negative met/not_met classifications separately from unexpected abstentions, unsupported assertions and correct abstentions; numeric and report-status mismatches are separate. Individual rows retain expected/actual labels and evidence paths. Exit 0 means report written, not all cases passed. CI prints results without forcing a perfect score; malformed fixtures fail. No writes to fixture or source, provider/Studio calls, new rendering, production policy changes or automatic acceptance.

Real-score coverage: zero. All 12 rights-reviewed historical work IDs and pinned score blob hashes are recorded as excluded because the bundled MXL/MusicXML files have no audited section-preserving native ABC mapping. Do not label reconstructed material as a real-score benchmark or infer harmony/sections. Genre calibration and independent expert labels remain open. The next phase requires an audited compatible reference subset or separate descriptors for the actual reference dialect, with provenance and missing features reported.

[PR #178 exact-head CI](https://github.com/el-utama/yue2-music-director/actions/runs/46265470517) passed both OS, 497 tests each. Both benchmark results matched 24/24: 10 met, 7 not_met and 7 correctly unknown; zero numeric/report-status mismatches, unexpected abstentions or unsupported assertions. Merged at ca82353. This does not resolve the real-score or independent-label gap. See [active creative-quality roadmap](AUTONOMOUS_MUSIC_DIRECTOR_ROADMAP.md#active-creative-quality-execution-sequence--2026-11-29).
