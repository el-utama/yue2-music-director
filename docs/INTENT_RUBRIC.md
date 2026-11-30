# Explicit score intent rubric pilot

This is the first implementation following the [external literature review](EXTERNAL_MUSIC_AGENT_RESEARCH.md#second-literature-review--2026-11-29). It does not add an autonomous agent or change production policy. Prepare a local JSON rubric, specifying the actual musical intent, the planned decision and a supported observable test. Example using synthetic thresholds, not genre norms:

```json
{
  "schema": "score-intent-rubric-v1",
  "items": [
    {
      "id": "chorus-register",
      "priority": "prefer",
      "intent": "Make the chorus rise in register",
      "planned_decision": "Use a higher melodic register than the verse",
      "check": {
        "kind": "adjacent",
        "first": "verse#1",
        "second": "chorus#1",
        "voice": "Vocal",
        "field": "complete_attack_pitch_mean_delta_semitones",
        "op": "ge",
        "target": 3
      }
    },
    {
      "id": "intelligible-singing",
      "priority": "must",
      "intent": "Words must be delivered clearly",
      "planned_decision": "Review actual sung delivery",
      "check": {"kind": "deferred", "reason": "vocal_delivery"}
    }
  ]
}
```

Use the existing offline CLI (new output path):

```powershell
py -3 -m yue2_music_director.cli score-review local/song.abc --lyrics local/lyrics.txt --rubric local/rubric.json --out results/intent-evidence.json
```

Each item reports met, not_met or unknown, observed value and exact JSON pointer into the freshly computed craft evidence. The report binds the canonical rubric and decoded ABC/lyric text fingerprints, not filesystem byte hashes. Existing musical-review hard violations and soft flags remain visible; unknown/failed must items cannot be averaged away. A deferred must is explicitly unresolved at score stage. No global quality score, render permission, automatic revision or audio claim. CLI exit 0 means report written, not checks passed.

Supported check kinds: section (section, voice, field, op, target), adjacent (first, second, voice, field, op, target), deferred (reason). Voice Vocal/Ins, op ge/le/eq, finite numeric target, up to 24 unique items. Supported section fields: attack_count, attack_density_per_second, sounding_fraction, pitch_range_semitones, attack_pitch_mean, internal_silent_gap_count, longest_internal_silent_gap_seconds, repeated_relative_bar_occurrences, repeated_four_attack_windows. Adjacent fields: relative_window_multiset_jaccard, attack_density_delta_per_second, sounding_fraction_delta, pitch_range_delta_semitones, complete_attack_pitch_mean_delta_semitones. Only actual adjacent section occurrences can be compared; missing values and insufficient pattern windows stay unknown. Deferred domains: acoustic_arrangement, vocal_delivery, lyric_meaning, phonetic_alignment, harmonic_function, human_preference.

Intent/decision text is caller-authored; no automatic natural-language interpretation, semantic proof or independently calibrated thresholds. Pattern counts are descriptive proxies, not motif functions. See [composer craft limits](MUSICAL_REVIEW.md#experimental-composer-craft-evidence-v1). No external code or dataset incorporated, no audio access, network, provider, model or Studio calls. Retained artifacts untouched; new output is exclusive-create. Compare against independent labeled scores and obtain reliable pronunciation/phrase evidence before adding any bounded revision policy. [PR #176 exact-head CI](https://github.com/el-utama/yue2-music-director/actions/runs/46256496917) passed both OS (494 tests each; one Linux skip) and merged at e47ec2c. No live validation.

The [C5 bounded intent revision preview](INTENT_REVISION_PREVIEW.md) re-evaluates the same rubric before and after one guarded C4 proposal; no automatic brief extraction or production integration.
