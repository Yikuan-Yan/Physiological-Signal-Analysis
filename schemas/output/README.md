# Run-scoped output identity contract

Every newly generated result artifact is referenced by `run_manifest.json` through a
`result_artifacts` entry with `schema_version`, `path`, `sha256`, and `bytes`. The
parent run manifest supplies the immutable `run_id`, `created_at_utc`, resolved
config hash, input-manifest hash, code commit, dependency-lock hash, and validation
status. Tabular outputs additionally carry `run_id` and `config_sha256` columns so
mixed-run joins fail before analysis.

The run manifest is validated by
`schemas/run_manifest/run_manifest.schema.json`. Artifact bytes are valid only when
their recorded hash and size match and the parent manifest has
`validation_status: pass`.
