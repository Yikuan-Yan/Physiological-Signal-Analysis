Run ID: `20260711T030031Z-888a1b4-29093352-mit-bih-psg-exploratory-proxy-v2`

Config SHA-256: `29093352a5516950c024050a983ae7eb873bc9fd1b1bdd8f74d908af84c52325`

# MIT-BIH PSG Exploratory Proxy Dataset Decision

## Decision

Retain MIT-BIH PSG for implementation validation and exploratory proxy examples only. Do not promote annotation-token or oxygen proxy outputs to validated medical scores.

- Records: 18.
- Evidence tiers: `{"manual_source_alignment_needed": 10, "respiratory_annotation_learning_ready": 6, "source_context_only": 2}`.
- Source-comparison rows requiring review: 15.
- Oxygen rows requiring artifact review: 3.

## Expansion gate

Add a richer PSG dataset only for a separately specified and validated question requiring adjudicated respiratory events, arousals, airflow/effort, or externally scored oxygen events.
