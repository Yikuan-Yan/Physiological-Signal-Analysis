# HRV v2 Before/After Comparison

Date: 2026-07-11  
Replacement run: `20260711T004738Z-4006f45-6f9108b5-fantasia-hrv-core-v2`  
Code commit: `4006f459c8866ff19b70758ee420dbae7f775770`  
Legacy baseline: tracked `results/hrv/` artifacts from reviewed commit `1d5125c`

## Decision

The v2 run passes all 14 HRV core gates and supersedes the legacy HRV result,
report, and figure artifacts. The legacy artifacts remain available only for
historical comparison. This decision is limited to reproducible method
development on Fantasia and does not support clinical, diagnostic, personal
baseline, or device claims.

The run manifest lists 16 result artifacts. Their recorded sizes and SHA-256
hashes were independently recalculated after the run with zero failures.

## Time-Domain Topology

| Measure | Legacy | v2 | Change |
| --- | ---: | ---: | ---: |
| Windows | 977 | 977 | 0 |
| Successive pairs | 279,771 | 278,127 | -1,644 |
| Windows containing false successive pairs | 324 | 0 | -324 |
| Maximum false pairs in one window | 62 | 0 | -62 |
| Exact-boundary assignments changed | — | 5 | +5 |

The removed 1,644 pairs were created when legacy code filtered out excluded
intervals and then called `diff()` on the compacted array. V2 retains
`interval_index` and requires both intervals to be valid and consecutive.
Across windows, the maximum absolute RMSSD change was 43.2615 ms and the
maximum absolute pNN50-fraction change was 0.06111. V2 names the field
`pnn50_fraction` and renders it as a percentage only in reports.

## Frequency Acceptance Flow

| Measure | Legacy | v2 |
| --- | ---: | ---: |
| Nominal windows | 977 | 977 |
| Valid frequency windows | 969 | 681 |
| Records with at least one valid window | 40 | 38 |
| Accepted bridged gaps | not measured | 0 |
| False successive pairs in accepted windows | not measured | 0 |

V2 rejected 149 windows for fewer than 150 intervals in the selected segment
and 147 for selected-segment duration below 240 s. Records `f2o08` and `f2y09`
lost all primary-policy frequency windows. Of 977 windows, 324 contained more
than one contiguous NN segment; the maximum was 63 segments, and the maximum
excluded-duration proxy was 114.388 s.

The valid-window reduction is intentional: legacy Welch interpolation crossed
excluded intervals, whereas v2 selects one longest contiguous NN segment and
requires both Welch and Lomb-Scargle to use it.

## Numerical Attribution

The accepted 681 windows were recomputed with two controlled ablations.

| Effect (new minus comparator) | Metric | Median delta | Maximum absolute delta |
| --- | --- | ---: | ---: |
| Selected segment minus compacted NN, both 64 s Welch | LF power | 0.000 ms² | 517.513 ms² |
| Selected segment minus compacted NN, both 64 s Welch | HF power | 0.000 ms² | 603.170 ms² |
| Selected segment minus compacted NN, both 64 s Welch | LF/HF | 0.000 | 6.172 |
| 120 s minus 64 s Welch, same selected segment | LF power | 25.090 ms² | 3,701.333 ms² |
| 120 s minus 64 s Welch, same selected segment | HF power | 4.513 ms² | 2,147.267 ms² |
| 120 s minus 64 s Welch, same selected segment | LF/HF | 0.0473 | 12.569 |
| 120 s minus 64 s, same selected segment | Lomb LF/HF | 0.000 | < 1e-12 |

The median segment effect is zero because 653 windows already had one
segment. Its large worst-case changes occur only where legacy interpolation
crossed gaps. The Welch `nperseg` change affects Welch estimates but, as
expected, does not materially change Lomb-Scargle on the same samples.

At record level, among the 38 records retaining valid windows, v2-minus-legacy
median changes were -1.263 ms² for Welch LF power, -0.423 ms² for Welch HF
power, +0.0438 for Welch LF/HF, and 0.000 for Lomb LF/HF. Maximum absolute
record-median changes were 424.540 ms², 352.895 ms², 3.922, and 2.354,
respectively. These totals combine eligibility, segment selection, right-closed
boundary assignment, and the Welch `nperseg` update; the ablation above
separates the two dominant computational causes.

## Threshold Sensitivity

These counts describe segment-selection eligibility; alternate thresholds
would require a separate versioned rerun before publication.

| Minimum duration | Minimum intervals | Eligible windows | Records represented |
| ---: | ---: | ---: | ---: |
| 180 s | 120 | 783 | 39 |
| 210 s | 150 | 732 | 39 |
| 240 s | 150 | 681 | 38 |
| 270 s | 150 | 626 | 38 |

`f2y09` remains unrepresented even at 180 s/120 intervals; `f2o08` becomes
eligible below the primary 240 s duration threshold. The primary policy stays
at 240 s/150 intervals because it was selected before the controlled rerun and
is explicit in config version `2.0`.

## Artifact Experiment

At the 3% injection rate, median relative RMSSD error under v2 conservative
censoring was 0.11%-0.17% across the four artifact types. Oracle topology
repair was exactly 0% for RMSSD, SDNN, and pNN50 across all 12,800 oracle
scenarios, as required for a synthetic upper bound. No-correction RMSSD error
remained large for missed beats (673.76%), extra beats (275.27%), and ectopic
short-long pairs (288.88%), while timestamp jitter produced 6.20%.

The legacy interpolation/rescale rows are not a valid repair comparator:
missed and extra beats change event topology, which value interpolation cannot
restore. They remain in the legacy table only to document why the strategy was
removed. V2 reports reference/observed/corrected beat and interval counts,
usable coverage, and explicit topology-restored status.

## Reproduction

```powershell
.venv\Scripts\physio-signal-lab.exe validate-data --manifest data/manifests/fantasia.csv
.venv\Scripts\physio-signal-lab.exe run-ecg-core --config configs/hrv/core.yaml --run-root runs
.venv\Scripts\python.exe scripts/audit_hrv_v2.py runs/20260711T004738Z-4006f45-6f9108b5-fantasia-hrv-core-v2
```

The controlled runner rejects a dirty worktree, writes to an ignored pending
directory, requires the generated report decision to pass, records one shared
`run_id`/`config_sha256` across analysis tables, and atomically renames the run
directory only after success.
