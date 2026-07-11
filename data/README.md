# Data Materialization Contract

This repository tracks metadata required to identify and verify public inputs,
but it does not redistribute raw physiological recordings.

## Tracked Metadata

- `manifests/`: source URLs, local destinations, inclusion state, and available
  checksum evidence.
- `selections/`: frozen selection definitions or references used by reviewed
  runs.

## Untracked Materialized Data

- `raw/`: downloaded WFDB and EDF recordings; ignored by git.
- `interim/`: local intermediate data; ignored by git.

Use the domain validation commands after materialization:

```bash
uv run physio-signal-lab validate-data --manifest data/manifests/fantasia.csv
uv run physio-signal-lab validate-sleep-edf --config configs/sleep_edf/default.yaml
uv run physio-signal-lab validate-mit-bih-psg --config configs/mit_bih_psg/default.yaml
```

A `no_raw_data` package must retain this file, `manifests/`, `selections/`,
schemas, source code, configuration, and the dependency lock. It excludes only
materialized raw/interim data and local environments.
