# Historical reference profile v1

C2 initial descriptive pilot. Read the existing rights-reviewed OpenScore Lieder corpus directly rather than inventing native ABC sections or importing Libretto data. Use the existing knowledge launcher:

```powershell
music.cmd --knowledge --reference-profile
```

No database build required. The report is printed as JSON; optional shell redirection can retain a new local report. Fresh source asset checks (manifest source revision/license/rights, unique work and score identity, all three asset hashes per work) use the existing knowledge-bank reader. Output has manifest SHA-256, source revision, per-work metadata and asset hashes, numerical descriptors, overall and per-manifest-genre min/median/max and observed work count/missing IDs. No raw lyric text, raw notation or recording content is emitted. Each work has equal weight; no pooled events and no percentiles as targets.

Bundled population: twelve historical works, six Canzonets (Haydn), five Lieder (Schubert, one cycle) and one Parlour song (Bishop). These are manifest categories, not independent genre samples. Composer, genre, language and era are confounded. The single-work category describes one work, not a distribution suitable for inference. Original recipe and observed-candidate inventories are excluded.

Metrics reuse the existing v3 historical descriptors: written pitch span, step/leap/repeated/ascending document-order note-event fractions, rest and lyric-bearing note counts, automatic RomanText recognized/slash/distinct-spelling fractions. They do not merge tied attacks, resolve polyphonic document order into a performed melody, infer section labels or actual silence/durations, or verify harmonic functions. These are not directly comparable to the native ABC craft fields; no native score thresholds, cadence or quality judgments. Missing metrics stay null, not zero. No production changes, new dependencies, external data or model calls. No modern genre calibration. This is independently implemented, not a port of Libretto; external code/license audit and compatible reference metrics remain pending. [PR #179 exact-head CI](https://github.com/el-utama/yue2-music-director/actions/runs/46266733329) passed both OS (501 tests each) and merged at 7731f82. Both OS reported all ten descriptor fields for all twelve works. Median pitch span: Canzonet 16, Lied 17, Parlour song 12 semitones. Median step/leap/repeat fractions respectively: Canzonet .516/.35825/.0958; Lied .5017/.2658/.2326; Parlour song .4076/.3319/.2605. Independent medians need not sum to one. No modern genre inference.

See [C1 benchmark](COMPOSER_BENCHMARK.md), [knowledge bank](KNOWLEDGE_BANK.md) and [active roadmap](AUTONOMOUS_MUSIC_DIRECTOR_ROADMAP.md#active-creative-quality-execution-sequence--2026-11-29).

For explicit written durations and tie-aware attack evidence, see the separate [written vocal rhythm pilot](REFERENCE_RHYTHM.md).
