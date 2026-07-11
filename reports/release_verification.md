# Release Verification

Release candidate: `physio-signal-lab-0.2.0-rc1`

Release config: `configs/release/candidate.yaml`
Status: locally verified; GitHub Actions is the publication gate.

## Contract

The release builder requires a clean worktree and requires `source_commit` to
resolve to `HEAD`. It writes into a temporary directory, normalizes copied text to
LF, computes internal SHA-256 values, runs the embedded verifier, creates a
deterministic ZIP, verifies the ZIP in place, extracts it, runs the verifier again,
and only then atomically renames the archive. Failures leave no destination or
pending directory.

Every release contains `SOURCE_COMMIT`, `source.tar.gz`, `pyproject.toml`,
`uv.lock`, source and resolved configs, manifests, schemas, model manifests, the
three verified runs, reports, `checksums.sha256`, and `verify_release.py`. Raw data,
VCS internals, virtual environments, caches, symlinks, hard links, duplicate ZIP
entries, unchecked extra files, and unsafe paths are rejected.

## Evidence

- Unit/integration tests prove byte stability for repeated builds, LF
  normalization, checksum-tamper rejection, atomic cleanup, required content, and
  no-raw policy.
- A local pre-final builder exercise verified 118 internal files and produced
  SHA-256 `2285e8d0e18872d4855bda54186ac84b6c298b317401ae633758b5e8bf6d55e8`.
  It was deliberately discarded because it referenced pre-final run IDs.
- `release-linux` builds the canonical CI archive. `release-windows` downloads and
  verifies that exact artifact rather than rebuilding it.
- The final archive hash is authoritative only in the adjacent `.zip.sha256`
  sidecar. It is not embedded here, avoiding a self-referential archive hash.

## Publication rule

The release is publishable only when all upstream CI jobs and both cross-platform
release jobs pass. A locally produced archive is a candidate, not evidence that a
different CI artifact passed.
