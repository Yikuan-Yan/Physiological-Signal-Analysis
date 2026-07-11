# Artifact Status

The tracked analysis artifacts from commit
`1d5125cd5890d93e5f3a83c43be052b414049522` remain in place for auditability,
but they are not all valid quantitative baselines.

Machine-readable status and reason codes are defined in
[`artifact_status.json`](artifact_status.json). The registry is authoritative
until a verified run explicitly supersedes a group.

| Domain | Status | Use |
| --- | --- | --- |
| HRV results, reports, and figures | `invalidated` | Historical comparison only |
| Sleep-EDF/YASA results, reports, and figures | `provisional` | Method-development evidence only |
| MIT-BIH PSG results, reports, and figures | `exploratory_proxy` | Exploratory implementation evidence only |
| `hrv-core-v0.1.0` | `invalidated` | Historical release evidence only |

## Handling Rules

- Do not overwrite legacy artifacts in place.
- New quantitative artifacts must belong to an immutable `run_id`.
- Report builders must reject invalidated artifacts unless an explicit legacy
  comparison mode is selected.
- A status becomes `superseded` only after code, tests, regenerated artifacts,
  and comparison reports are linked to the verified replacement run.
- Raw data are governed separately by the data manifests and are not assigned a
  derived-artifact status here.
