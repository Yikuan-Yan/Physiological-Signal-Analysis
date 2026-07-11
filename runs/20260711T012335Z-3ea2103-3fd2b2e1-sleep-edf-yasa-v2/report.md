# Sleep-EDF v2 Evaluation Report

Run ID: `20260711T012335Z-3ea2103-3fd2b2e1-sleep-edf-yasa-v2`

## Scope

This is a participant-level method-development evaluation. It does not make clinical, diagnostic, treatment, or personal sleep-quality claims.

## Identity and Window

- Participants: 20; records: 20.
- Corrected participant IDs separate cohort, series, subject, and night; legacy 400-419 subject IDs are deprecated.
- Primary window: `fixed_elapsed_operational`; label-informed: False.
- Full-record and reference-trim modes are sensitivity analyses, not interchangeable primary definitions.

## YASA Runtime

- Model: `yasa_3ch_no_demographics`; SHA-256 `3d27d440c94c61d8013c81c91693ad88810af2ddae85b62f4bc797f6e2464beb`.
- Worker environment: `0002adcf3f8c20cad69b16ccf8ae5b41543e2b68ca16e575d7b614ff4ab60b7b`.
- Completed full-record workers: 20/20; warnings: 0.
- Configuration: Fpz-Cz EEG, horizontal EOG, submental EMG, no demographics.

## Pooled Epoch Metrics

| model | accuracy | balanced accuracy | macro-F1 | kappa |
| --- | ---: | ---: | ---: | ---: |
| always_wake | 0.6434 | 0.2000 | 0.1566 | 0.0000 |
| frozen_development_majority | 0.1860 | 0.2000 | 0.0627 | 0.0000 |
| leave_one_participant_out_majority | 0.6434 | 0.2000 | 0.1566 | 0.0000 |
| yasa_3ch_no_demographics | 0.8040 | 0.7170 | 0.6573 | 0.6683 |

Primary baselines do not fit on the evaluated participant's own labels. The per-record majority oracle is retained only as diagnostic output.

## Window-Extent Sensitivity

- Fixed subset records: SC4001, SC4011.
- Mean changed-label fraction, full inference then crop vs cropped-input inference: 0.1424.
- Mean absolute probability shift: 0.051832.

## Gates

- PASS: exact model and isolated environment hashes match the validated smoke gate.
- PASS: worker warnings are empty and probability rows sum to one.
- PASS: predictions and probabilities share one run identity.
- PASS: participant-level and hierarchical-bootstrap outputs are present.
- PASS: all five canonical stages appear in stage and confusion schemas.
