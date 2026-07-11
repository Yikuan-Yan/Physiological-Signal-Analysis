# Repository Structure

This repository is organized by analysis domain and artifact type. The root is kept for project-level engineering files only.

## Top-Level Layout

- `configs/`: runnable YAML configurations grouped by domain.
- `data/`: materialization contract, tracked manifests/selections, and ignored raw/interim data.
- `docs/`: durable project documentation, reviews, translations, and long-range plans.
- `figures/`: tracked visual outputs grouped by domain.
- `reports/`: human-readable analysis reports grouped by domain.
- `results/`: tracked CSV outputs grouped by domain.
- `src/physio_signal_lab/`: Python package source.
- `tests/`: pytest coverage for data contracts, numerical logic, reports, and CLI-facing workflows.
- `releases/`: frozen release bundles. These may intentionally preserve older internal names for reproducibility.
- `runs/`: immutable run-scoped provenance and validation evidence.
- `schemas/`: versioned contracts for run, artifact, package, config, manifest, and result metadata.

## Domain Layout

- `configs/hrv/core.yaml`
- `configs/sleep_edf/default.yaml`
- `configs/mit_bih_psg/default.yaml`
- `reports/hrv/`
- `reports/sleep_edf/`
- `reports/mit_bih_psg/`
- `results/hrv/`
- `results/sleep_edf/`
- `results/mit_bih_psg/`
- `figures/hrv/`
- `figures/sleep_edf/`
- `figures/mit_bih_psg/`

## Documentation Layout

- `docs/project/`: project state, historical reviews, and dataset decisions.
- `docs/reviews/`: dated repository reviews and audits.
- `docs/zh/`: archived Chinese-language source documentation.
- `docs/plans/`: long-range project plans when tracked.

`reports/` is reserved for pipeline-generated analysis reports. Durable project
documentation must not be added under `reports/`.

## Evidence Layout

- `ARTIFACT_STATUS.md` and `artifact_status.json`: authoritative legacy-artifact disposition.
- `runs/<run_id>/run_manifest.json`: code, config, input, environment, and artifact identity.
- `runs/<run_id>/validation.json`: machine-readable validation result.
- `schemas/`: contracts used to validate new evidence and packages.

Raw recordings are excluded from git, but `data/manifests/`,
`data/selections/`, and `data/README.md` must remain in a no-raw-data package.

## Naming Rules

- Domain directories use stable dataset or analysis names: `hrv`, `sleep_edf`, `mit_bih_psg`.
- Default runnable configs are named `default.yaml`, except single-stage core workflows such as `hrv/core.yaml`.
- Reports use concise names inside domain folders instead of repeating the domain prefix.
- Result CSVs keep their workflow prefix when multiple batch sizes or record sets coexist.
- Release bundle internals are treated as frozen artifacts and are not used as current-path examples.

## Current Entry Points

```bash
uv run python -m physio_signal_lab.cli validate-data --manifest data/manifests/fantasia.csv
uv run python -m physio_signal_lab.cli run-ecg-core --config configs/hrv/core.yaml
uv run python -m physio_signal_lab.cli validate-sleep-edf --config configs/sleep_edf/default.yaml
uv run python -m physio_signal_lab.cli validate-mit-bih-psg --config configs/mit_bih_psg/default.yaml
```
