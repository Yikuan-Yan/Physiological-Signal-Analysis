Run ID: `20260711T021634Z-3d5e6a8-b78fdcfe-mit-bih-psg-exploratory-proxy-v2`

Config SHA-256: `b78fdcfe064746fb14fb757f724cae36e7b8285582f961a667a5fa0ac60c06ae`

# MIT-BIH PSG Exploratory Proxy Dataset Decision

## Decision

Retain MIT-BIH PSG for implementation validation and exploratory proxy examples only. Do not promote annotation-token or oxygen proxy outputs to validated medical scores.

- Records: 18.
- Evidence tiers: `{"manual_source_alignment_needed": 10, "respiratory_annotation_learning_ready": 6, "source_context_only": 2}`.
- Source-comparison rows requiring review: 15.
- Oxygen rows requiring artifact review: 3.

## Expansion gate

Add a richer PSG dataset only for a separately specified and validated question requiring adjudicated respiratory events, arousals, airflow/effort, or externally scored oxygen events.
