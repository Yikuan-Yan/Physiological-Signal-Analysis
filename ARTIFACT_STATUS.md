# Artifact Status

The tracked analysis artifacts from commit
`1d5125cd5890d93e5f3a83c43be052b414049522` remain in place for auditability,
but they are not all valid quantitative baselines.

Machine-readable status and reason codes are defined in
[`artifact_status.json`](artifact_status.json). The registry is authoritative
until a verified run explicitly supersedes a group.

| Domain | Status | Use |
| --- | --- | --- |
| Legacy HRV results, reports, and figures | `superseded` | Historical comparison only |
| HRV v2 run `20260711T004738Z-4006f45-6f9108b5-fantasia-hrv-core-v2` | `valid` | Reproducible method-development evidence |
| Legacy Sleep-EDF/YASA results, reports, and figures | `superseded` | Historical comparison only |
| Sleep v2 run `20260711T013859Z-e6efae6-3fd2b2e1-sleep-edf-yasa-v2` | `valid` | Reproducible method-development evidence |
| Legacy MIT-BIH PSG results, reports, and figures | `superseded` | Historical comparison only |
| MIT-BIH v2 run `20260711T021634Z-3d5e6a8-b78fdcfe-mit-bih-psg-exploratory-proxy-v2` | `valid` | Exploratory implementation evidence only |
| `hrv-core-v0.1.0` | `invalidated` | Historical release evidence only |

## Handling Rules

- Do not overwrite legacy artifacts in place.
- New quantitative artifacts must belong to an immutable `run_id`.
- Report builders must reject invalidated or superseded artifacts unless an explicit legacy
  comparison mode is selected.
- A status becomes `superseded` only after code, tests, regenerated artifacts,
  and comparison reports are linked to the verified replacement run.
- Raw data are governed separately by the data manifests and are not assigned a
  derived-artifact status here.
