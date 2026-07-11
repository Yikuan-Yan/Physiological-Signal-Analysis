# YASA Runtime and Sleep-EDF Validation

Date: 2026-07-11

Verified run: `20260711T025413Z-362ee60-efd6fb3f-sleep-edf-yasa-v2`
Disposition: pass for participant-level method development; not a clinical sleep assessment.

## Runtime contract

The isolated worker used Python 3.9.25, YASA 0.6.5, and scikit-learn 0.24.2. The
worker environment hash is
`0002adcf3f8c20cad69b16ccf8ae5b41543e2b68ca16e575d7b614ff4ab60b7b` and the
model artifact hash is
`3d27d440c94c61d8013c81c91693ad88810af2ddae85b62f4bc797f6e2464beb`.
Warnings are errors. The two-record smoke test and the 20-record controlled run
reported zero warnings, deterministic labels/probabilities, complete class
columns, and probability row sums within `1e-12`.

## Evaluation contract and result

The corrected parser produced 20 participants and 20 records with cohort, series,
subject, and night represented separately. The primary window is the preregistered
`fixed_elapsed_operational` window and does not inspect target labels. Primary
baselines do not fit on the held-out participant's labels; the per-record majority
oracle is segregated as diagnostic output.

On 28,782 primary-window epochs, YASA achieved accuracy 0.8040, balanced accuracy
0.7170, macro-F1 0.6573, and Cohen's kappa 0.6683. Participant/hierarchical
bootstrap 95% intervals were 0.7646–0.8402 for accuracy and 0.6121–0.6992 for
macro-F1. Full-record accuracy was 0.8236, while the reference-trim sensitivity
window produced 0.7477; these values are intentionally not substituted for the
primary result.

Replacing the warning-producing legacy runtime changed 1.59% of primary labels;
the macro-F1 delta was -0.00137. A separate two-record inference-extent experiment
changed 14.24% of labels when comparing full inference then crop with cropped-input
inference, showing that window extent is a material method choice.

## Evidence

- Run report: `runs/20260711T025413Z-362ee60-efd6fb3f-sleep-edf-yasa-v2/report.md`
- Model/runtime manifests: `environments/yasa_worker/`
- Independent audit: `scripts/audit_sleep_v2.py`
- Static evidence gate: `scripts/validate_yasa_worker_evidence.py`

## Residual limitations

The model is a fixed historical classifier and was not retrained. The evaluation is
limited to one selected night per participant and three channels. Results do not
constitute diagnosis, treatment advice, or personal sleep-quality scoring.
