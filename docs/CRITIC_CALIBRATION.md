# Retained audio critic calibration (C6 pilot)

The [neutral listening director](LISTENING_DIRECTOR.md) stores descriptive MOSS excerpt observations, not calibrated musical-quality scores. The [human feedback ledger](HUMAN_FEEDBACK.md) binds whole-take ratings to an exact audio identity. These two evidence types are not interchangeable. The retained Director advisory decision is also not an item-level listening judgment; ASR disagreement and technical headroom cannot establish perceived musical quality.

Use only the already completed original autonomous take. No model loading, audio processing, inference, new recognition, provider access or audio transfer is performed. From the repository root:

```powershell
py -3 -m yue2_music_director.cli critic-calibration --job JOB --out results/critic-inventory.json
```

The report verifies the retained original through the existing historical source loader, including original audio hash, neutral packet and raw receipt identity, and exact-source listening ledger. It lists both excerpts and all seven frozen observation fields, with model unknowns and unannotated claims separately. Existing whole-take ratings, Director advisory, ASR diagnostic and technical screens are displayed separately; no semantic inference from them. No approval transfer to a finished candidate. Keep all output local and Git-ignored; it contains private observations and identifiers.

For actual item comparison, have a human listen to the matching local excerpt, record their observation independently before reading the model claim where practicable, then record agree, disagree or uncertain. Prepare a local JSON object of schema critic-excerpt-annotations-v1 with exactly source (copy report source identity), listening_packet_sha256 (copy report hash), and items. Each item has excerpt (1 or 2), field (one of VOCAL, INSTRUMENTS, PHRASING, DYNAMICS, CHANGES, TAIL, LIMITS), verdict and observation (nonempty human note). Unknown model claims cannot be called agreement/disagreement; an uncertain annotation is preserved separately. Omit unassessed fields. Use a fresh output path:

```powershell
py -3 -m yue2_music_director.cli critic-calibration --job JOB --annotations local/critic-annotations.json --out results/critic-calibration.json
```

The result retains item-level disagreements, uncertainty, missing labels and unknown model fields. Counts describe one source, not accuracy, statistical calibration, acceptance thresholds or a global artistic score. It does not establish the annotator's independence. Whole-take ratings cannot substitute for excerpt labels; multiple ledger entries are retained rather than averaged. No new production gate or auto-revision. Inputs remain immutable and a new report is created exclusively.

The existing retained reference was positively rated by the operator, while prior MOSS descriptions and technical/ASR results have distinct limitations. The actual private packet, exact audio and listening ledger are unavailable from the repository connector; no real labels were generated or copied to Git. Real local comparison remains required before claiming calibration. Tests use synthetic retained artifacts with original and continuation lineage, both excerpt outcomes, missing annotations, identity/duplicate guards, no overwrite or replay. PR #186 merged at 0f1194c after [exact-head CI #1256](https://github.com/el-utama/yue2-music-director/actions/runs/46332282478): 525 tests per OS (one Ubuntu skip), all five new tests passed. See [C7 controlled artistic validation](CONTROLLED_ARTISTIC_VALIDATION.md); actual execution requires separate authorization.
