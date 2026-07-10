# Repository Review: 2026-07-11

## Executive Decision

The repository is a well-documented research prototype with reproducible inputs,
tracked outputs, explicit clinical boundaries, and a passing automated test suite.
It is not ready to use its current HRV artifacts as a trusted quantitative
baseline because two defects can silently alter the reported physiological
metrics.

This review records findings only. It does not claim that the numerical defects
have been corrected. Any correction should be followed by regeneration of the
HRV CSV files, report, and release bundle.

## Scope And Verification

Reviewed areas:

- repository layout, packaging, configuration, CLI, manifests, and release flow;
- Fantasia ECG peak matching, RR/NN construction, time-domain HRV,
  frequency-domain HRV, artifact experiments, and bootstrap uncertainty;
- Sleep-EDF label alignment, sleep-stage evaluation, and sleep-quality metrics;
- MIT-BIH PSG annotation parsing, respiratory burden, SpO2/ODI proxy, and
  dataset-readiness gates;
- tests and tracked result/report contracts.

Verification performed from the repository root:

```text
.venv\Scripts\python.exe -m pytest -q
70 passed in 11.71s

.venv\Scripts\python.exe -m compileall -q src tests
passed

git diff --check
passed
```

The numerical review also used the tracked full-data HRV outputs and local raw
data to quantify the impact of the findings below.

## Fatal Findings

### F-1: Artifact interpolation preserves the wrong interval topology

Status: **Open**

Location: `src/physio_signal_lab/evaluation/artifacts.py`,
`apply_strategy()`.

The `interpolate_flagged_intervals` strategy interpolates values while keeping
the corrupted interval count, then rescales every interval to restore the total
recording span. Missed beats reduce the interval count and spurious beats
increase it, so value interpolation alone cannot restore the original beat
topology.

A constant reference sequence demonstrates the failure:

```text
reference:       [1000, 1000, 1000, 1000] ms
missed-beat fix: [1333.3, 1333.3, 1333.3] ms
extra-beat fix:  [800, 800, 800, 800, 800] ms
```

Although both repaired sequences retain a 4000 ms span, they imply 45 bpm and
75 bpm instead of the original 60 bpm. The correction also modifies intervals
that were never flagged.

Required correction:

- reconstruct missed and spurious beats at the beat-timestamp level;
- split missed-beat long intervals and merge intervals around spurious beats;
- keep unaffected intervals unchanged;
- add exact-recovery tests for constant and variable reference sequences.

### F-2: RMSSD and pNN50 bridge excluded RR/NN gaps

Status: **Open**

Locations: `src/physio_signal_lab/features/rr_nn.py`, `window_metrics()`;
`src/physio_signal_lab/features/hrv_time.py`, `time_domain_hrv()`.

The pipeline filters to `is_nn == True` and then calculates `np.diff()` over the
compacted array. Two valid NN intervals separated by one or more excluded
intervals therefore become an artificial successive pair.

Measured impact in the tracked full-data output:

```text
HRV windows reviewed:                    977
windows containing bridged pairs:        324
artificial successive pairs:           1,644
maximum absolute RMSSD difference:    43.26 ms
maximum absolute pNN50 difference:    0.0611
```

Required correction:

- retain `interval_index` or beat identity through metric computation;
- include an NN difference only when the original interval indices are
  consecutive;
- add regression tests with invalid intervals between otherwise valid NN
  intervals.

## Serious Findings

### S-1: Partial frequency windows are accepted as valid

Status: **Open**

Location: `src/physio_signal_lab/features/hrv_frequency.py`,
`frequency_domain_hrv()`.

Frequency validity is gated only by the number of NN intervals. It does not
enforce a minimum elapsed duration or nominal-window coverage. Of the 969
tracked windows reported as valid Welch windows, 33 are shorter than 240 s,
nine are shorter than 60 s, and the shortest is 32.848 s. These values enter
record medians and the record-level bootstrap.

Required correction: add minimum duration and coverage gates, define the
frequency-resolution requirement, and exclude or explicitly label incomplete
terminal windows.

### S-2: MIT-BIH `epoch_index` is an annotation sequence number

Status: **Open**

Location: `src/physio_signal_lab/mit_bih_psg.py`,
`read_annotation_epochs()`.

The code derives `epoch_index` with `enumerate()` while deriving onset from the
annotation sample. Five tracked records start their annotations after the
recording origin:

| Record | First annotation onset |
| --- | ---: |
| `slp14` | 180 s |
| `slp16` | 780 s |
| `slp37` | 60 s |
| `slp59` | 660 s |
| `slp61` | 600 s |

All are assigned `epoch_index = 0`. A downstream join by epoch index can
therefore be displaced by up to 13 minutes.

Required correction: derive the absolute epoch index from sample, sampling
rate, and epoch length with alignment validation, or rename the field to
`annotation_index`.

### S-3: pNN50 is stored as a fraction without a unit-bearing name

Status: **Open**

Locations: `src/physio_signal_lab/features/hrv_time.py` and
`src/physio_signal_lab/reporting.py`.

The implementation returns a value in `[0, 1]`, but the output column and report
call it `pNN50` without declaring that it is a fraction. For example, the
reported value `0.113` represents 11.3%, not 0.113%.

Required correction: either emit `pnn50_pct` in `[0, 100]` or rename the current
value to `pnn50_fraction` and format it as a percentage in reports.

### S-4: The HRV report gate validates presence rather than correctness

Status: **Open**

Location: `src/physio_signal_lab/reporting.py`, `_gate_rows()`.

The artifact gate checks only that four artifact names exist, the frequency
gate passes when at least one value is non-null, the uncertainty gate checks a
row count, and the no-diagnostic-claim gate is hard-coded to pass. Corrupted or
scientifically inadequate outputs can therefore receive an overall pass.

Required correction: validate completeness, finite-value coverage, ranges,
duration requirements, artifact invariants, and report claims. Checks that
cannot be automated should return `not_run`, not `pass`.

## Minor Finding

### N-1: Exact window-boundary intervals move to the following window

Status: **Open**

Location: `src/physio_signal_lab/features/rr_nn.py`, `window_metrics()` and
`frequency_window_metrics()`.

Using `floor(end_time / window_seconds)` assigns an interval ending exactly at
300 s to the next window. Five such intervals exist in the tracked data.
Choose and document a half-open or right-closed convention, then add exact
boundary tests.

## Residual Scientific Boundaries

- The ODI implementation is a documented project-defined proxy, not an
  externally validated clinical ODI scorer.
- Manual source-AHI and SpO2 artifact adjudication remains necessary for the
  records already identified by the repository.
- The current release bundle is not a complete offline reproducibility
  snapshot and does not include an SBOM or signed provenance.
- The repository must continue to be described as a research and education
  workbench, not clinical decision-support software.

## Recommended Repair Order

1. Correct artifact topology reconstruction and add exact recovery tests.
2. Preserve NN adjacency for RMSSD and pNN50 and regenerate time-domain outputs.
3. Add frequency-duration gates and regenerate frequency/uncertainty outputs.
4. Correct the MIT-BIH epoch index contract.
5. clarify the pNN50 unit contract.
6. Strengthen report gates, then rebuild the HRV report and release bundle.

## Repository Organization Decision

Durable project documentation belongs under `docs/`; generated analysis
artifacts remain separated by type under `reports/`, `results/`, and `figures/`.
The adopted documentation layout is:

```text
docs/
  project/     Project state, historical reviews, and dataset decisions
  reviews/     Dated repository reviews and audits
  zh/          Archived Chinese-language source documentation
  plans/       Long-range plans where tracked
```
