# MIT-BIH PSG Exploratory Proxy Validation

Date: 2026-07-11

Verified run: `20260711T030031Z-888a1b4-29093352-mit-bih-psg-exploratory-proxy-v2`
Disposition: pass as exploratory implementation evidence; clinical validation remains out of scope.

## Validation result

The controlled run processed 18 records and bound 47 output artifacts to a schema
1.0 run manifest. Twelve CSV identity tables and one Parquet identity table contain
one run/config identity. All 72 required source files passed availability, checksum,
and required-file-set validation.

Absolute epoch reconstruction changed 3,284 annotation rows across `slp14`,
`slp16`, `slp37`, `slp59`, and `slp61`; the maximum offset was 26 epochs and the
maximum source-grid error was 0.004 s. Annotation sequence order remains available
as a distinct field.

Whole-record QC evaluated 29,424 windows across 101 channels. Ninety-nine channel
summaries passed and two were marked `review_required`: a 120 s respiratory dropout
in `slp41` and a 360 s SV dropout in `slp60`. The late-dropout fixture proves QC is
not limited to record starts.

Respiratory fields are explicitly named proxies and no forbidden legacy clinical
field was emitted. Oxygen proxy output is available for five records; minimum valid
coverage was 95.63%, with three records flagged for artifact review. A stratified
five-window manual implementation subset covers alignment, clean oxygen, artifact,
low burden, and high burden cases; it is not represented as clinical validation.

## Evidence

- Run report and dataset decision: `runs/20260711T030031Z-888a1b4-29093352-mit-bih-psg-exploratory-proxy-v2/`
- Independent audit: `scripts/audit_mit_v2.py`
- Scientific tests: `tests/test_mit_bih_psg.py`

## Residual limitations

Annotation-token burden and oxygen event rates are implementation proxies. Source
AHI comparisons expose large differences for several records and require expert
review before any clinical interpretation. Two records lack usable annotation
tokens, and thirteen records have no SpO2 channel.
