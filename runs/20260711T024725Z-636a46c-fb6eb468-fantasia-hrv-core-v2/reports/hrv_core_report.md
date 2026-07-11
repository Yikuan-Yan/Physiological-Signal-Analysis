# HRV Core Report

## Question and Scope

This report evaluates a reproducible ECG to RR/NN to HRV workflow on the PhysioNet Fantasia Database v1.0.0. The scope is method validation: data access, reference annotation alignment, R-peak detector behavior, RR/NN interval construction, artifact sensitivity, frequency-domain method sensitivity, and record-level uncertainty.

This report does not make medical, diagnostic, risk-scoring, personal baseline, or treatment claims.

## Dataset and Protocol

- Dataset: Fantasia Database v1.0.0.
- License: Open Data Commons Attribution License v1.0, as recorded in `data/manifests/fantasia.csv`.
- Records analyzed: 40 total; 20 young and 20 old.
- Sex balance: {'F': 20, 'M': 20}.
- Age range: 21-85 years.
- Sampling rates: {250.0: 39, 333.0: 1}.
- Channels: {'RESP|ECG': 20, 'RESP|ECG|BP': 20}.
- ECG non-finite samples: 4217 across 8 records; detector input used explicit linear interpolation for those samples and retained counts in output tables.

## Reproducibility

From a fresh environment with the raw Fantasia files already present under `data/raw/fantasia/1.0.0`:

```bash
uv sync --frozen --extra dev
uv run python -m physio_signal_lab.cli validate-data --manifest data/manifests/fantasia.csv
uv run python -m physio_signal_lab.cli run-ecg-core --config configs/hrv/core.yaml
uv run pytest -q
```

The current manifest validation produced structurally_valid=True, raw_data_available=True, 0 missing files, 0 checksum mismatches, and 0 missing record files.

## R-Peak Detector Benchmark

The official `.ecg` annotations are treated as reference annotations, not absolute truth. NeuroKit2 was evaluated record-by-record at 50 ms and 100 ms tolerances.

- 50 ms total TP/FP/FN: 285032/1280/502.
- 50 ms median sensitivity: 0.99969.
- 50 ms median PPV: 0.99948.
- 50 ms median F1: 0.99936.
- 50 ms median absolute timing error: 8.0 ms.

| record | F1 | FP | FN | median abs error |
| --- | --- | --- | --- | --- |
| f1o09 | 0.9726 | 277 | 0 | 8.0 ms |
| f2o08 | 0.9784 | 247 | 64 | 20.0 ms |
| f2o06 | 0.9800 | 210 | 4 | 8.0 ms |
| f2y09 | 0.9859 | 65 | 182 | 4.0 ms |
| f2o09 | 0.9860 | 152 | 22 | 28.0 ms |

Worst-case overlay plots are stored in `figures/hrv/peak_failures/`.

## RR and NN Intervals

RR intervals use all adjacent reference annotations. NN intervals are the subset where both endpoint annotation symbols are `N` and interval duration is within 300-2000 ms.

- RR intervals: 285,494.
- NN intervals: 280,748.
- Excluded intervals: 4,746.
- Exclusion reasons: {'non_normal_endpoint': 4739, 'invalid_rr_duration': 7}.
- 5 min windows: 977; median valid fraction 1.0000.
- Window RMSSD median: 34.118 ms.

## Artifact Sensitivity

Artifact experiments injected missed beat, spurious extra beat, timestamp jitter, and ectopic-like short-long interval pairs at rates 0.1%, 0.5%, 1%, and 3%, with 20 repeats and fixed seeds.

- Scenario rows: 38,400.
- Strategies: ['conservative_censoring', 'no_correction', 'oracle_topology_repair'].

| artifact | strategy | median RMSSD rel error | median SDNN rel error | median pNN50 rel error |
| --- | --- | --- | --- | --- |
| ectopic_short_long | conservative_censoring | 0.14% | 0.05% | 0.22% |
| ectopic_short_long | no_correction | 288.88% | 60.24% | 62.44% |
| ectopic_short_long | oracle_topology_repair | 0.00% | 0.00% | 0.00% |
| missed_beat | conservative_censoring | 0.17% | 0.05% | 0.28% |
| missed_beat | no_correction | 673.76% | 231.27% | 41.83% |
| missed_beat | oracle_topology_repair | 0.00% | 0.00% | 0.00% |
| spurious_extra_beat | conservative_censoring | 0.11% | 0.01% | 0.23% |
| spurious_extra_beat | no_correction | 275.27% | 127.22% | 37.41% |
| spurious_extra_beat | oracle_topology_repair | 0.00% | 0.00% | 0.00% |
| timestamp_jitter | conservative_censoring | 0.14% | 0.01% | 0.24% |
| timestamp_jitter | no_correction | 6.20% | 0.73% | 15.91% |
| timestamp_jitter | oracle_topology_repair | 0.00% | 0.00% | 0.00% |

## Frequency-Domain HRV and Method Sensitivity

Primary frequency analysis interpolates the NN tachogram to 4 Hz and uses Welch PSD. Lomb-Scargle is reported as a normalized sensitivity analysis on the unevenly sampled series; its band powers are not treated as the same physical units as Welch `ms^2` powers.

- Nominal windows: 977.
- Windows with enough selected-segment intervals: 828.
- Windows with at least one contiguous NN segment: 977.
- Windows meeting selected-segment duration threshold: 681.
- Valid shared-segment Welch/Lomb windows: 681.
- Records with at least one valid frequency window: 38.
- Invalid reasons: {'insufficient_nn_intervals': 149, 'insufficient_segment_duration': 147}.
- Median Welch LF power: 626.522 ms^2.
- Median Welch HF power: 206.067 ms^2.
- Median Welch LF/HF ratio: 2.525.
- Median Lomb LF/HF ratio: 1.904.
- Median Lomb-Welch LF/HF ratio delta: -0.541.

LF/HF is reported only as a secondary descriptive metric and is not interpreted as autonomic balance.

## Record-Level Uncertainty

Uncertainty is estimated by bootstrapping record-level window medians, so records rather than beats or windows are the resampling unit.

- MeanNN: 1,026.165 ms (95% CI 989.893-1,051.099 ms).
- SDNN: 54.787 ms (95% CI 41.758-74.584 ms).
- RMSSD: 32.678 ms (95% CI 26.917-50.559 ms).
- pNN50: 11.31% (95% CI 4.50%-25.04%).
- Welch LF power: 720.650 ms^2 (95% CI 301.639-1,263.793 ms^2).
- Welch HF power: 180.052 ms^2 (95% CI 128.594-479.622 ms^2).
- Welch LF/HF ratio: 2.293 (95% CI 1.789-3.390).
- Lomb LF/HF ratio: 1.794 (95% CI 1.341-2.220).

## Core Gate Decision

| gate | status | evidence |
| --- | --- | --- |
| Fantasia 40 records readable and inventoried | pass | 40 inventory rows |
| Manifest structure validated | pass | 0 invalid metadata rows; states={'present_local_hash': 123} |
| Raw files available and checksum-consistent | pass | 0 missing files; 0 checksum mismatches; 0 missing record files |
| R-peak detector evaluated against reference annotation | pass | 40 records at 50 ms; median F1 0.9994 |
| RR and NN intervals separated with exclusion reasons | pass | 280748 NN, 4746 excluded |
| Four artifact classes quantified | pass | 38400 artifact scenarios |
| Frequency analysis compares Welch and Lomb-Scargle | pass | 681 valid frequency windows |
| Uncertainty reported at record level | pass | 27 bootstrap CI rows |
| No diagnostic or personal baseline claims | pass | Report wording restricted to method and reproducibility claims |
| No false successive interval pairs | pass | 0 false pairs |
| No accepted bridged gaps | pass | 0 accepted gaps |
| Accepted frequency windows meet duration policy | pass | minimum 240 s; 681 accepted |
| Artifact repair topology invariants | pass | 12800 oracle scenarios checked |
| pNN50 schema is unambiguous | pass | pnn50_fraction is required; legacy pnn50 is forbidden |
| Report inputs share one run and config hash | pass | all five analysis tables must contain one identical identity pair |

**Decision:** pass the current public-data HRV core implementation gate for method-development purposes.

## Limitations

- Fantasia is a single-session resting laboratory dataset, not longitudinal or ambulatory monitoring.
- Reference annotations may contain uncertainty and are not treated as error-free truth.
- RR/NN rules are explicit and conservative; alternative beat classification rules may change HRV values.
- Artifact experiments are controlled perturbations, not estimates of real device artifact prevalence.
- Frequency-domain results depend on interpolation, PSD settings, windowing, and band definitions.
- No personal baseline, disease detection, stress inference, sleep quality, or device-purchase conclusion follows from this analysis.

## Next Direction

The next defensible step is a report review pass: inspect the five worst peak overlays, review artifact sensitivity trade-offs, and decide whether to freeze a version tag before optional Sleep-EDF/YASA expansion.
