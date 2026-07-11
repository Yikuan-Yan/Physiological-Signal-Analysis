# Final Review Response

Date: 2026-07-11

Review source: `docs/Physiological_Signal_Analysis_Review_and_Action_Plan.md`
Local disposition: release candidate approved for method-development scope, subject to green GitHub Actions.

## Closure matrix

| Finding | Original defect | Change and direct evidence | Numerical impact | Residual limitation | Verified run | Status |
| --- | --- | --- | --- | --- | --- | --- |
| HRV-TOPO-001 | Artifact repair destroyed beat/RR topology | Beat-time injection, endpoint identity, adjacency masks, synthetic invariants | 0 false successive pairs; oracle recovery exact in 12,800 cases | Synthetic artifact prevalence is not real-world prevalence | HRV final | Closed |
| HRV-TIME-001 | RMSSD/pNN50 used false adjacency; pNN50 unit ambiguous | Successive-pair mask; `pnn50_fraction` schema | Conservative RMSSD error 0.11%–0.17% at 3% artifact rate | Alternative NN policies can change values | HRV final | Closed |
| HRV-FREQ-001 | Compaction bridged excluded gaps and accepted short windows | Contiguous segments, explicit 240 s policy, invalid reasons | Accepted windows 969 → 681; 38/40 records retained | PSD/window settings remain method choices | HRV final | Closed |
| HRV-REPORT-001 | Presence-only gates | Machine-readable scientific gates and mixed-run rejection | All 14 report gates pass | Method scope only | HRV final | Closed |
| SLEEP-ID-001 | `400`–`419` parsed as participant IDs | Cohort/series/subject/night parser and refreshed preflight | 20 correct participant groups | One selected night per participant | Sleep final | Closed |
| SLEEP-WIN-001 | Full-record WAKE dominated headline | Fixed elapsed primary window; full/trim sensitivity modes | Primary accuracy 0.8040 vs full 0.8236 vs trim 0.7477 | External sleep-opportunity timestamps unavailable | Sleep final | Closed |
| SLEEP-BASE-001 | Majority baseline read evaluation labels | Always-WAKE, frozen-development, and leave-one-participant-out baselines | YASA macro-F1 0.6573 vs primary majority macro-F1 0.1566 | No independent learned baseline | Sleep final | Closed |
| SLEEP-STAT-001 | Epoch-IID uncertainty and missing stage/calibration analyses | Participant/hierarchical bootstrap, stage/confusion/calibration/coverage outputs | Macro-F1 95% CI 0.6121–0.6992 | 20-participant uncertainty remains broad | Sleep final | Closed |
| YASA-ENV-001 | Model loaded under incompatible sklearn with warnings | Isolated exact runtime, model/environment hashes, warning-as-error gate | 1.59% primary labels changed; macro-F1 delta -0.00137 | Historical fixed model, not retrained | Sleep final | Closed |
| YASA-EXTENT-001 | Inference extent not declared | Full-input primary plus cropped-input sensitivity | 14.24% label change on two-record sensitivity subset | Subset is intentionally small | Sleep final | Closed |
| MIT-EPOCH-001 | Sequence index substituted for absolute epoch | Separate sequence/absolute indices with grid checks | 3,284 rows corrected; max offset 26 | Source annotation semantics still require domain review | MIT final | Closed |
| MIT-QC-001 | Only record-start readiness checked | Whole-record sliding QC and late-dropout tests | 29,424 windows; two channels review-required | QC thresholds are engineering thresholds | MIT final | Closed |
| MIT-PROXY-001 | Respiratory/oxygen outputs implied clinical metrics | Versioned proxy names, scaling/masks/coverage, manual subset | Five oxygen records; minimum valid coverage 95.63% | No clinical validation; several source deltas large | MIT final | Mitigated |
| CLI-001 | Optional sleep imports broke core CLI | Subcommand lazy imports and actionable extras error | Core `--help` passes without sleep extra | Sleep commands still require declared extra/worker | n/a | Closed |
| CFG-001 | CWD-dependent paths and untyped configs | Config-relative resolution, strict schemas, semantic bounds, containment | Three production configs validate | Schema evolution requires explicit version migration | n/a | Closed |
| MAN-001 | Checksums conflated local and upstream evidence | v2 state machine separates declared/observed hashes; preflight preserves evidence | All final raw files present with local hash evidence | Upstream declared hashes are not available for every dataset | n/a | Closed |
| SCHEMA-001 | Outputs lacked an explicit identity contract | Each new artifact reference has schema 1.0; parent manifest binds run/config/input/time | 87 final artifacts schema-bound | Large row-level outputs are not all migrated to Parquet | all final | Closed for P0 |
| REL-HASH-001 | Mutable directory hashes changed across newline/platform | LF canonicalization, deterministic ZIP, internal/external hashes | Repeated fixture archives are byte-identical | Canonical published artifact is CI Linux build | n/a | Closed |
| REL-ATOMIC-001 | Failed release could leave partial output | Temporary build, multilayer verification, atomic rename | Synthetic failure leaves no output | Filesystem atomicity assumes same-volume rename | n/a | Closed |
| CI-001 | No scientific/platform/release matrix | Python 3.11–3.13 core, sleep, worker, lint/type, mini integration, freshness, Linux/Windows release jobs | Local full suite: 137 passed, 1 skipped before final-run freshness updates | Overall line coverage remains 59%; invariant coverage is prioritized | n/a | Closed for P0; P1 coverage open |

## Final run IDs

- HRV: `20260711T024725Z-636a46c-fb6eb468-fantasia-hrv-core-v2`
- Sleep: `20260711T025413Z-362ee60-efd6fb3f-sleep-edf-yasa-v2`
- MIT-BIH PSG: `20260711T030031Z-888a1b4-29093352-mit-bih-psg-exploratory-proxy-v2`

## Disposition

All release-blocking scientific, provenance, warning, schema, and archive-integrity
requirements have executable gates and passing local evidence. MIT respiratory and
oxygen results remain explicitly exploratory proxies. Overall coverage improvement
and clinical/external validation remain follow-up work and do not broaden the
method-development release claim.
