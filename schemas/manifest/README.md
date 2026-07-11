# Manifest schema v2

CSV manifests use the exact column order defined by `MANIFEST_COLUMNS` in
`physio_signal_lab.manifest` and the row contract in `manifest-row-v2.schema.json`.

- `declared_sha256` is an externally declared checksum and requires a non-empty
  `declared_sha256_origin`.
- `observed_sha256` is a checksum measured from a local download. It is never
  promoted to upstream evidence.
- Relative `local_path` values resolve against the manifest file directory.
- Validation reports structural validity separately from raw-data availability
  and assigns one state per row.
