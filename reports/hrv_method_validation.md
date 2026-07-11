# HRV Method Validation

Date: 2026-07-11

Verified run: `20260711T024725Z-636a46c-fb6eb468-fantasia-hrv-core-v2`
Disposition: pass for public-data method development; not a clinical or personal baseline.

## Validation result

The controlled run processed 40 Fantasia records, 285,494 RR intervals, and 977
five-minute windows. All 123 manifest files were present and matched their locally
observed SHA-256 evidence. The run manifest validates against schema 1.0 and binds
16 output artifacts to the code commit, config, input manifest, dependency lock,
creation time, and run ID.

Scientific gates passed:

- false successive NN pairs: 0;
- accepted frequency windows crossing excluded gaps: 0;
- accepted frequency windows below the 240 s duration policy: 0;
- topology-repair failures across 12,800 oracle scenarios: 0;
- `pNN50` is emitted as `pnn50_fraction` and reported as a percentage only after
  explicit conversion;
- all report inputs carry one run ID and one config hash.

## Numerical impact

The corrected frequency policy accepted 681 of 977 nominal windows, versus 969 in
the invalidated legacy output. The reduction is explained by 149 windows with
insufficient NN intervals and 147 with insufficient contiguous duration; 38 of 40
records retained at least one valid frequency window. This is an expected
consequence of refusing to compact across excluded intervals.

At a 3% injected artifact rate, conservative topology-preserving censoring kept
median RMSSD relative error near 0.11%–0.17% across missed beats, extra beats,
short-long pairs, and timestamp jitter. The legacy interpolation strategy produced
material errors and remains invalidated. Exact oracle topology repair recovered
ground truth in every checked scenario.

## Evidence

- Run report: `runs/20260711T024725Z-636a46c-fb6eb468-fantasia-hrv-core-v2/reports/hrv_core_report.md`
- Run validation: `runs/20260711T024725Z-636a46c-fb6eb468-fantasia-hrv-core-v2/validation.json`
- Independent audit: `scripts/audit_hrv_v2.py`
- Direct invariants: `tests/scientific_invariants/`

## Residual limitations

Fantasia is a single-session laboratory dataset. Reference annotations are not
treated as error-free truth, and frequency results remain sensitive to window,
segment, interpolation, and PSD choices. No diagnosis, longitudinal inference, or
individual baseline claim is supported.
