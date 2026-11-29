# Offline artistic knowledge bank — pilot

Operator decision 2026-11-27: offline-first SQLite + FTS5/BM25. Optional
CPU semantic retrieval later only if measured useful; no GPU or embedding
API dependency. Hosted creative providers remain a separate explicit boundary.

## Run from the repository checkout (Windows)

```cmd
music.cmd --knowledge --build
music.cmd --knowledge --search "Schnee" --role lyricist
music.cmd --knowledge --search "Schubert" --role composer
```

Build uses only bundled bytes and creates a disposable local/knowledge-bank.sqlite
index. Repeat build replaces the derived index only after all records validate.
Search opens read-only and returns bounded metadata and measured descriptors,
not raw lyrics. No provider or Studio calls, no network, no model download.
A missing FTS5 module is an explicit failure; no online fallback.

## Source and evidence

Five historical German Lieder from Schubert/Müller's Winterreise are bundled
from OpenScore Lieder at a pinned revision. The manifest records exact upstream
Git blob checksums and per-work identifiers, authors, rights and source paths.
CC0 covers the corpus contribution; the underlying 1827 works are historical
public-domain originals. No recording rights claimed. See manifest and license.
Automatic Roman-text annotations are model estimates, not verified harmony.
The lyric files are automatically extracted score text, not guaranteed original
poem order or stanza boundaries. MusicXML descriptors are not acoustic evidence.
No contemporary lyrics or private operator data are included.

This is a limited source-specific pilot: 12 unique works (five German, seven English), 12 score files,
12 lyric files and 12 automatic harmony files. The counts are bundled inventory; PR #120 verified the previous seven in Windows/Linux CI. The five-work English expansion is subject to exact-head CI. Historical art song is not a
representative sample of modern multilingual songwriting. This is lexical
retrieval, not semantic RAG. The text-only creative CLI now offers an opt-in versioned numeric context;
historical numeric context remains opt-in in autonomous production; see [Autonomous CLI](AUTONOMOUS_CLI.md#historical-knowledge-in-autonomous-production-explicit-opt-in). PR #126 adds a separate explicit authored-style option.
Raw text must remain local by default. No open-ended corpus importer or
editorial quality claim. R02/R03/R13 remain open (issue #117).

## Larger offline import (same reviewed source)

The full Winterreise manifest pins 24 works and 72 assets at the exact source
revision. Obtain that source checkout/archive once on any connected machine,
then copy the extracted directory to the Windows host. No network is used by:

```cmd
music.cmd --knowledge --build --source-dir "D:\\OpenScore Lieder"
```

All required files must match the manifest; partial or changed inputs fail
without replacing the existing index. The full external import (24 German plus seven bundled English works = 31 expected) is not yet verified; only the bundled subset and failure paths are tested. This does not import arbitrary
new corpus sources. V2 adds lexical type/token ratio (not rhyme or semantic
quality), notated vocal rests, key signatures and consecutive pitch interval
counts (not acoustic phrasing or a verified voice-separated polyphonic analysis).
Rebuild the disposable v1 index to use v2. No hosted transfer or creative calls during import.

## English pilot and opt-in text-only creative context

Haydn/Shakespeare's She never told her love (1795) and Bishop/Payne's
Home, Sweet Home (1823) add historical English song. The underlying authors
died more than 170 years ago; the pinned OpenScore transcriptions are CC0.
The full external Winterreise import retains all seven bundled English works
(31 total expected if the full source is present). No modern genre coverage.

### English canzonet expansion — 2026-11-29

Added five distinct songs from Haydn's 1794 first set: Despair, Fidelity, A Pastoral Song, The Mermaid's Song and Recollection (Hob. XXVIa:28, 30, 27, 25, 26). The [Wellcome catalogue](https://wellcomecollection.org/works/mqk6heyu) and [Morgan Library first edition](https://www.themorgan.org/music-manuscripts-and-printed-music/261676) establish the historical publication; the [Royal College of Surgeons](https://rcseng.ac.uk/library-and-publications/library/blog/anne-hunter-and-haydn/) attributes the first-set words to Anne Hunter (1742–1821). Haydn died in 1809. The same pinned OpenScore CC0 revision supplies all fifteen exact upstream assets. Selection requires original English text, a score, automatic harmony and matching Git blob hashes. No new recordings, modern arrangements or contemporary genre claims. The extracted sung text may repeat words and lose stanza boundaries. This is actual source ingestion, not generated training data. Rebuild the derived index after updating the checkout; existing frozen job contexts stay unchanged. Independent artistic usefulness remains open.

From a checkout with an editable install, run the text-only CLI with
`python -m yue2_music_director.creative_core --repo . --job sample --request "A quiet goodbye" --knowledge-query home`.
This previews local evidence, no provider calls. Adding both `--confirm-text`
and `--confirm-knowledge-context` permits sending bounded numerical observations
only to Composer and Lyricist; no reference titles, query, raw text, melody,
source paths or IDs in the added provider context. Query and provenance remain
in local job identity, and resume uses frozen evidence even if the index changes.
The opt-in must be repeated on resume. No actual provider or Studio calls were
made by this PR; mock tests only. The production launcher now supports explicit historical numeric selection with separate confirmation; it does not retrieve historical knowledge automatically. The separate text-only path above retains its own confirmation flags.
Numerical descriptors are not proof of artistic usefulness; no semantic or
multilingual query translation is implemented.

## Descriptive craft analysis v3

Rebuild with `music.cmd --knowledge --build` to upgrade a v2 derived index. The v3 feature contract is unchanged by the English expansion. New features measure repeated three-word token sequences, punctuation-delimited group counts/length and repeated group fractions, relative notated melodic step/leap/repeat/ascending events, and conservatively recognized automatic RomanText chord-symbol counts and fractions. Ratios are descriptive, not targets. Empty denominators return null. Slash symbols are not a verified secondary-dominant count. Harmony annotations are machine estimates; no chord duration, cadence, or harmonic-function guarantee. Score-extracted text does not preserve reliable verse/line boundaries, so these are not rhyme, hook, storytelling, sentiment or prosody scores. New explicitly opted-in creative jobs use numeric payload v2; old v1 receipts reproduce the original fields and guidance without changing their saved snapshot or needing the old index. No new provider calls, GPU or live artistic evaluation.

## Retrieval diagnostic v1

After building the bundled twelve-work index, run `music.cmd --knowledge --benchmark`. This reads the existing database and pinned benchmark fixture only. It verifies every work and source asset hash in the index and reports top-three retrieval for 17 developer-labeled cases: three Composer identity lookups, five Lyricist lexical tasks, four Lyricist thematic paraphrases, three negative controls and two unscored Composer technique probes. Identity and lexical hit@3 are regression guards; paraphrase and abstention results are diagnostics, not mandatory pass thresholds. Report includes mean reciprocal rank at 3 for labeled positives, retrieved IDs, case rationales and no artistic acceptance. The exact bundled twelve-work inventory is required for v1; a full external import or later corpus expansion must be evaluated with a separately versioned fixture. No raw text transfer, writes, GPU, provider or Studio calls. The labels are developer-authored from the actual source text, not independent human relevance judgments. Composer technique relevance and creative output evaluation need separate source-backed labels and human review. [PR #171 exact-head CI](https://github.com/el-utama/yue2-music-director/actions/runs/46250647140) passed: identity 3/3, lexical 5/5, negative 3/3, paraphrase 0/4; both OS jobs agreed. Two technique probes unscored.

## Experimental English concept fallback v1

After building the historical index, use `music.cmd --knowledge --search "unspoken affection concealed sorrow" --role lyricist --concept` for a local pilot. `music.cmd --knowledge --benchmark --concept` compares unchanged lexical retrieval against the candidate on the original seventeen cases and nine additional development probes. The original benchmark is not modified. The additional probes are developer-authored and visible during development; neither set is independently held out.

The candidate preserves all lexical hits in their existing order. On a Lyricist lexical miss only, it scans bounded English source text and title for general authored thematic neighborhoods, requires at least two distinct shared concepts and at least half the query concepts, and ranks by shared count, rarity and stable work ID. Output contains local concept IDs and numerical observations, never raw lyrics. Composer remains lexical, since verified musical technique labels are absent. No embedding model, learned semantic representation, language translation, negation analysis, musical understanding or modern-genre coverage is claimed. False associations and lexical false positives remain possible. No new dependency, GPU, download, provider or Studio call. Both autonomous and text-only creative jobs remain on the existing lexical selection and frozen numeric-only payload contract; production admission requires independent relevance evaluation. Exact-head CI pending.


PR #172 exact-head [CI](https://github.com/el-utama/yue2-music-director/actions/runs/46252497640) passed both OS and merged. Original paraphrase 0/4 to 3/4; additional 3/5 to 4/5; all seven negative controls and eight lexical/identity controls retained. This is internal development evidence, not independent held-out validation. Concept fallback remains experimental and outside production.

## Historical reference profiles

Use `music.cmd --knowledge --reference-profile` for [descriptive reference profiles](REFERENCE_PROFILE.md) derived directly from checksum-verified bundled assets, without building a database. Dialect and sample limitations are explicit; no native calibration or production selection change.

Use `music.cmd --knowledge --reference-rhythm` for the separate [written vocal rhythm profile](REFERENCE_RHYTHM.md), reporting unsupported-stream coverage rather than guessing.

The [optional untimed-grace mode](REFERENCE_RHYTHM.md#optional-untimed-grace-written-duration-mode) audits unsupported notation and reports v1/v2 coverage separately.
