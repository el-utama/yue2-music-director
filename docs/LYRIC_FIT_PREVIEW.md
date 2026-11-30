# Bounded lyric–melody fit preview (C4 pilot)

The [native control contract](knowledge/NATIVE_CONTROL_CONTRACT.md#installed-artistic-guides-and-lyric-schedule-evidence) and [native audit checkpoint](NATIVE_AUDIT_CHECKPOINT.md) establish section-first-note scheduling with a soft bias, not a word or syllable map. The older phrase-rhythm equal-bar allocation is approximate and is not used for this preview. Retained line timing is not acoustic phoneme evidence. No new Studio or provider calls are needed.

From an installed repository environment at the repository root:

```powershell
py -3 -m yue2_music_director.cli lyric-fit-preview local/song.abc --lyrics local/lyrics.txt --language en --section verse#1 --out results/fit-preview.json
```

Explicitly select one normalized section occurrence. The command uses [pinned CMUdict](PHONETIC_LYRICS.md) and the supported native ABC parser. It sums dictionary syllable ranges for the section and counts tie-aware notated attacks. It does not use lexical stress to infer musical accents. Unknown syllable counts, unsupported language/score, mismatched sections or a boundary-crossing tie prevent a proposal. Parenthetical whole-line cue exclusion is inherited from the phonetic evidence; mixed inline cues may make the aggregate unreliable.

Only under the explicit planning hypothesis of one attack per dictionary syllable, when even the minimum syllable count exceeds the attack count, the preview may split one longest eligible untied, non-accidental note into two equal native-supported durations at the same pitch, with deterministic earliest tie-breaking. No incoming tie may be split. This adds one distinct notated attack and keeps total sounding duration. A note split may change articulation or aesthetic intent; it is not a verified improvement or a requirement of YuE2.

The candidate is stored only as text in a new local JSON report, not applied to any input. Exact source patch, score/lyric text hashes, unchanged headers, key timeline, bar lengths, sections, chord spellings, all other parsed events, and an exact +1 attack check protect the baseline, instruments and other sections. No automatic repeat, render authority, production integration, or acoustic/word-note alignment claim. Review or discard the candidate manually. The JSON includes private score text; keep it local and Git-ignored. Input text hashes are UTF-8 decoded text fingerprints (lyric BOM removed), not a claim about original file bytes.

Tests use original synthetic scores and the actual pinned lexicon: one-note candidate, unchanged outside material, insufficient/unknown evidence, ties, repeated section occurrence, no-overwrite and no calls. PR #184 merged at 7e47ab0 after [exact-head CI #1254](https://github.com/el-utama/yue2-music-director/actions/runs/46330595643): 515 tests per OS, one Ubuntu skip, all four new tests passed. See [C5 bounded revision preview](INTENT_REVISION_PREVIEW.md) for explicit intent comparison. C4 still needs defensible phrase alignment and independent artistic validation before a broader stress-aware fitting or production policy.
