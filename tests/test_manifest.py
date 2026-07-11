from __future__ import annotations

import csv
import hashlib
from pathlib import Path

from physio_signal_lab.manifest import MANIFEST_COLUMNS, validate_manifest


def _sha256(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _row(
    *,
    local_path: str,
    declared: str = "",
    origin: str = "",
    observed: str = "",
    source_url: str = "https://example.test/file",
) -> dict[str, str]:
    return {
        "schema_version": "2.0",
        "dataset": "fixture",
        "version": "1.0",
        "doi": "doi",
        "license": "license",
        "access_date": "2026-07-11",
        "source_url": source_url,
        "record_id": "_metadata",
        "local_path": local_path,
        "declared_sha256": declared,
        "declared_sha256_origin": origin,
        "observed_sha256": observed,
        "included": "true",
        "exclusion_reason": "",
    }


def _write_manifest(path: Path, rows: list[dict[str, str]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=MANIFEST_COLUMNS)
        writer.writeheader()
        writer.writerows(rows)


def test_manifest_state_machine_distinguishes_hash_provenance(tmp_path: Path):
    local = tmp_path / "local.bin"
    local.write_bytes(b"local")
    upstream = tmp_path / "upstream.bin"
    upstream.write_bytes(b"upstream")
    unverified = tmp_path / "unverified.bin"
    unverified.write_bytes(b"unverified")
    mismatch = tmp_path / "mismatch.bin"
    mismatch.write_bytes(b"actual")
    manifest = tmp_path / "manifest.csv"
    _write_manifest(
        manifest,
        [
            _row(local_path="missing.bin"),
            _row(local_path="unverified.bin"),
            _row(local_path="local.bin", observed=_sha256(b"local")),
            _row(
                local_path="upstream.bin",
                declared=_sha256(b"upstream"),
                origin="physionet_sha256s",
            ),
            _row(local_path="mismatch.bin", observed=_sha256(b"expected")),
            _row(local_path="invalid.bin", source_url="not-a-url"),
        ],
    )

    validation = validate_manifest(manifest)

    assert validation.state_counts == {
        "missing": 1,
        "present_unverified": 1,
        "present_local_hash": 1,
        "verified_upstream": 1,
        "checksum_mismatch": 1,
        "invalid_metadata": 1,
    }
    assert not validation.structurally_valid
    assert not validation.raw_data_available
    assert not validation.ok


def test_no_data_manifest_remains_structurally_valid(tmp_path: Path):
    manifest = tmp_path / "manifest.csv"
    _write_manifest(manifest, [_row(local_path="missing.bin", observed=_sha256(b"x"))])

    validation = validate_manifest(manifest)

    assert validation.structurally_valid
    assert not validation.raw_data_available
    assert validation.state_counts == {"missing": 1}
    assert validation.checksum_mismatches == ()
