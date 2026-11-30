# English phonetic lyric evidence pilot

C3 opt-in offline review using the bundled unmodified CMUdict and complete upstream license. Source bytes verified against pinned Git blob hashes on each load. No dependency, model, database, network lookup or GPU. From repository root (with project installed or src on PYTHONPATH):

```powershell
py -3 -m yue2_music_director.cli phonetic-lyrics --lyrics local/lyrics.txt --language en --out results/phonetic-lyrics.json
```

Use a new output path. Reports dictionary variants (ARPABET), vowel-nucleus counts, lexical stress patterns 0/1/2, line syllable min/max and every within-section line-ending pair. Exact tail starts at the final primary or secondary stressed vowel; subsequent stress digits stripped for comparison. All-variant match, variant-dependent match, no exact tail match, same word and unknown are separate statuses. Identical words are not treated as a creative rhyme. Vowelless entries do not imply zero sung syllables. Missing tokens leave line syllable range unknown; no spelling-based fallback. Non-English input remains unassessed. Standalone parentheses excluded; inline directions can remain in token evidence. Variant combinations are not contextual choices. The result contains private lyric tokens; keep local and Git-ignored, do not share automatically.

Frozen developer cases check night/light, blue/through, love/move, read/lead, identical words, unknown words, vowelless interjections and other near-spelling controls, plus beautiful stress and fire variant syllable bounds. Not independent expert ratings. No claim of natural lyric quality, musical stress, slant-rhyme classification, connected speech or actual sung phonemes. Existing Reviewer, production policies and receipts unchanged. C4 still requires verified phrase and note timing; this module does not map syllables to notes. PR #182 merged at 3b98ac6 after [exact-head CI #1253](https://github.com/el-utama/yue2-music-director/actions/runs/46329899471): 511 tests reported on each OS (one Ubuntu skip), 126,052 words loaded and all 9 rhyme plus 3 stress/syllable diagnostics passed. Windows exact byte preservation fixed with targeted .gitattributes rules. See [C4 bounded preview](LYRIC_FIT_PREVIEW.md).

See [source decision](PRONUNCIATION_SOURCE.md).
