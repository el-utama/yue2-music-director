# YuE2 Music Director readiness audit

- **Audit date** 2026-11-29
- **Audited baseline** [`5ceedd1df67d590a6fd63d199d5cef178e8a071d`](https://github.com/el-utama/yue2-music-director/commit/5ceedd1df67d590a6fd63d199d5cef178e8a071d), after PR #162

The local alpha is usable for draft export, offline previews, and supervised
song experiments. Routine autonomous song production still needs reliable
musical review before rendering, recoverable jobs, and human validation
of vocal delivery. The findings below are open at the audited baseline.
Track subsequent revisions with their implementation PR and verification
evidence in the [project register](../PROJECT_MEMORY.md).

## Scope and evidence

- Traced the Composer, Lyricist, editorial Reviewer, native planning and
  synthesis, ASR, Director, and Exporter paths, including receipt writes
  and resume behavior.
- Ran 460 tests on Linux with Python 3.12 and FFmpeg. The result was 459
  passes and one skip for Windows DPAPI. The exact PR #162 head passed
  both Windows and Linux Python 3.11 jobs. [CI run](https://github.com/el-utama/yue2-music-director/actions/runs/46133991775)
- Checked edge cases with synthetic data, mocked provider and Studio
  responses, and injected interruptions. The audit used the operator's
  recorded listening verdict and live export acceptance for Windows
  evidence. The fixtures spent zero hosted calls and zero GPU jobs.
  [Windows draft export acceptance](../PROJECT_MEMORY.md#live-draft-exporter-acceptance--2026-11-28)

## Open findings

### P1 — Intentional chorus repetition blocks synthesis

A valid synthetic score stopped solely on `identical_repeated_chorus`
with zero mandatory score violations. The default autonomous intent
starts with no approved soft flags. It has no way to carry a specific
editorial approval for a repeated chorus into the score review.

Carry the decision for the affected chorus through the existing review
contract. Test an explicitly requested exact repeat and a repeat that
violates the brief. Preserve the structural checks for both cases.
Requirements R01 and R03.
[Score comparison](https://github.com/el-utama/yue2-music-director/blob/5ceedd1/src/yue2_music_director/musical_review.py#L188-L199) · [Autonomous intent](https://github.com/el-utama/yue2-music-director/blob/5ceedd1/src/yue2_music_director/autonomous.py#L34-L53) · [Render decision](https://github.com/el-utama/yue2-music-director/blob/5ceedd1/src/yue2_music_director/artist_run.py#L81-L96)

### P1 — First-line preview misses phrase density and rests

The comparison preview accepted a synthetic 36-word replacement within
a two-second section with two vocal note attacks. The check validates
the retained score and request contract. A line break in the text does
not add a rest to the ABC score.

Show rough syllable counts, relevant attacks, available duration, and
observed notated rests before approval. Cover a reasonable replacement
and a severe density mismatch. Keep human listening as the acceptance
step for audible wording.
Requirements R01–R03.
[Comparison validation](https://github.com/el-utama/yue2-music-director/blob/5ceedd1/src/yue2_music_director/first_line_comparison.py#L31-L64)

### P1 — Root job cannot approve a changed native audio hash

The primary `--job` route rejects `--approve-audio-sha` before opening
the retained job. A changed file after Studio completion can therefore
block the root job even when the controlled recovery mechanism could
verify the current file against the original song and score receipts.

Extend the existing verified recovery to the root job. Cover an exact
hash, a mismatched hash, and unchanged native submission counts. Keep
explicit approval and the original journal.
Requirements R01, R08, and R09.
[CLI routing](https://github.com/el-utama/yue2-music-director/blob/5ceedd1/src/yue2_music_director/autonomous.py#L426-L434) · [Native identity check](https://github.com/el-utama/yue2-music-director/blob/5ceedd1/src/yue2_music_director/native_draft.py#L394-L411)

### P1 — Saved ASR response cannot resume without its final receipt

An injected interruption after the ASR response was written left a valid
synthetic response on disk. Resume failed on the missing `receipt.json`.
The render and ASR call counts each remained one.

Persist the verified response and its audio identity in a recoverable
record. Test interruption before a response, after a validated response,
and after receipt completion. Ambiguous external outcomes remain blocked.
Requirements R01, R08, and R09.
[Response write](https://github.com/el-utama/yue2-music-director/blob/5ceedd1/src/yue2_music_director/native_recognition.py#L103-L121) · [Resume path](https://github.com/el-utama/yue2-music-director/blob/5ceedd1/src/yue2_music_director/native_draft.py#L467-L480)

### P2 — Hosted stages run before the Studio preflight

With native planning simulated to fail for an unavailable Studio, the
confirmed launch had already called Composer, Lyricist, and Reviewer.
A new job can spend three hosted completions before hitting a known
local blocker.

Run a low-cost, read-only prerequisite check before hosted work on new
jobs. Keep the native check close to the actual Studio submission. Verify
zero hosted completions for a failed local preflight and preserve
recovery of previously submitted jobs.
Requirements R04, R08, and R09.
[Launch order](https://github.com/el-utama/yue2-music-director/blob/5ceedd1/src/yue2_music_director/autonomous.py#L89-L147) · [Studio preflight](https://github.com/el-utama/yue2-music-director/blob/5ceedd1/src/yue2_music_director/artist_run.py#L107-L127)

### P2 — Final status can omit a draft-level technical review

A synthetic draft carrying `technical_review_required` after audio hash
recovery finalized as `provisional` when other technical flags passed
and Director returned `retain_provisional`. Human listening remained
`pending`.

Carry the review status and its reason into the final result. Test both
an explicitly recovered draft and an ordinary provisional draft.
Requirements R01 and R08.
[Draft flags](https://github.com/el-utama/yue2-music-director/blob/5ceedd1/src/yue2_music_director/native_draft.py#L489-L509) · [Finalization](https://github.com/el-utama/yue2-music-director/blob/5ceedd1/src/yue2_music_director/autonomous.py#L187-L209)

## Engineering evidence and remaining validation

| Area | Evidence and remaining acceptance |
| --- | --- |
| Offline preview and Windows compatibility | Index builds and autonomous preview passed locally. The existing operator host passed the read-only Advisor check. Production fit on a fresh host remains open. [Hardware Advisor](HARDWARE_ADVISOR.md) |
| Draft Exporter | Windows samples passed for Single, EP, Album, and Playlist. A synthetic rerun verified that `v1` keeps the original LRC and `--snapshot v2` captures updated Studio timing. The verification message could identify the existing snapshot more clearly. Subtitle playback and phonetic alignment still need human review. [Snapshot behavior](RELEASE_EXPORT.md) |
| Autonomous songs | Supervised drafts are usable on the validated operator setup. Independent artistic acceptance across multiple songs and recovery on a fresh Windows installation remain open. [Acceptance register](../PROJECT_MEMORY.md#product-acceptance-register) |
| Distribution | Wheel build passed with 97 Python modules. The launcher, data and examples are available from the repository checkout. The project had no published GitHub Release at the audit date. First-use Windows validation remains open. [Fresh-host runbook](FRESH_INSTALL.md) · [GitHub Releases](https://github.com/el-utama/yue2-music-director/releases) |
| MCP and knowledge | The loopback client accepted a mismatched response ID in a mocked transport test. The offline inventory built 1,000 style recipes, 853 candidate reference IDs, and seven historical works, two in English. Broader Composer and Lyricist evaluation and rights-reviewed reference coverage remain open. [MCP response handling](https://github.com/el-utama/yue2-music-director/blob/5ceedd1/src/yue2_music_director/mcp.py#L104-L114) · [Corpus register](../PROJECT_MEMORY.md#corpus-and-knowledge-inventory--explicit-gap-not-optional-to-full-product) |

## Retained Verse 1 comparison

The original take lasted 182.2 seconds. The operator accepted the intro
and outro and heard words missing from the first line of Verse 1. The
same-score candidate sounded less intelligible to the operator. PR #163,
open when audited, records that listening verdict. The acoustic cause
remains unverified. Preserve the original take as the listening
reference. Compare the existing native requests, section lyric schedules,
and ASR results before selecting another intervention.
[Operator verdict](https://github.com/el-utama/yue2-music-director/pull/163)

For the next revision, start with the chorus decision and phrase
diagnostics, then complete root-job audio and ASR recovery. Validate
those changes offline before a separately authorized Windows listening
check. Keep prior export and Advisor acceptance as historical evidence.
