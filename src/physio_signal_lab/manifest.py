from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlparse
import csv
import hashlib
import re


MANIFEST_SCHEMA_VERSION = "2.0"
MANIFEST_COLUMNS = [
    "schema_version",
    "dataset",
    "version",
    "doi",
    "license",
    "access_date",
    "source_url",
    "record_id",
    "local_path",
    "declared_sha256",
    "declared_sha256_origin",
    "observed_sha256",
    "included",
    "exclusion_reason",
]
MANIFEST_STATES = {
    "declared",
    "missing",
    "present_unverified",
    "present_local_hash",
    "verified_upstream",
    "checksum_mismatch",
    "invalid_metadata",
}
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")


@dataclass(frozen=True)
class ManifestRow:
    schema_version: str
    dataset: str
    version: str
    doi: str
    license: str
    access_date: str
    source_url: str
    record_id: str
    local_path: Path
    declared_sha256: str
    declared_sha256_origin: str
    observed_sha256: str
    included: bool
    exclusion_reason: str


@dataclass(frozen=True)
class ManifestStateRow:
    record_id: str
    local_path: str
    state: str
    actual_sha256: str
    reason: str


@dataclass(frozen=True)
class ManifestValidation:
    row_count: int
    record_count: int
    checked_file_count: int
    missing_files: tuple[str, ...]
    checksum_mismatches: tuple[str, ...]
    missing_record_files: tuple[str, ...]
    invalid_metadata: tuple[str, ...]
    row_states: tuple[ManifestStateRow, ...]

    @property
    def structurally_valid(self) -> bool:
        return not self.invalid_metadata

    @property
    def raw_data_available(self) -> bool:
        return not self.missing_files

    @property
    def state_counts(self) -> dict[str, int]:
        counts: dict[str, int] = {}
        for row in self.row_states:
            counts[row.state] = counts.get(row.state, 0) + 1
        return counts

    @property
    def ok(self) -> bool:
        return self.structurally_valid and not (
            self.missing_files or self.checksum_mismatches or self.missing_record_files
        )


def _manifest_local_path(manifest_path: Path, value: str) -> Path:
    path = Path(value).expanduser()
    if not path.is_absolute():
        path = manifest_path.parent / path
    return path.resolve(strict=False)


def _metadata_reason(row: dict[str, str]) -> str:
    if row.get("schema_version") != MANIFEST_SCHEMA_VERSION:
        return "unsupported_schema_version"
    required_nonempty = [
        "dataset",
        "version",
        "license",
        "access_date",
        "source_url",
        "record_id",
        "local_path",
    ]
    missing = [name for name in required_nonempty if not str(row.get(name, "")).strip()]
    if missing:
        return f"missing_fields:{','.join(missing)}"
    if urlparse(str(row["source_url"])).scheme not in {"https", "http", "file"}:
        return "invalid_source_url"
    if str(row.get("included", "")).lower() not in {"true", "false"}:
        return "invalid_included_boolean"
    declared = str(row.get("declared_sha256", "")).lower()
    observed = str(row.get("observed_sha256", "")).lower()
    if declared and not SHA256_RE.fullmatch(declared):
        return "invalid_declared_sha256"
    if observed and not SHA256_RE.fullmatch(observed):
        return "invalid_observed_sha256"
    origin = str(row.get("declared_sha256_origin", ""))
    if declared and not origin:
        return "declared_sha256_origin_required"
    if origin and not declared:
        return "declared_sha256_required_for_origin"
    return ""


def read_manifest(path: str | Path) -> list[ManifestRow]:
    manifest_path = Path(path).resolve(strict=True)
    with manifest_path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames != MANIFEST_COLUMNS:
            raise ValueError(
                f"Unexpected manifest columns in {manifest_path}: {reader.fieldnames}"
            )
        rows = []
        for raw in reader:
            rows.append(
                ManifestRow(
                    schema_version=str(raw["schema_version"]),
                    dataset=str(raw["dataset"]),
                    version=str(raw["version"]),
                    doi=str(raw["doi"]),
                    license=str(raw["license"]),
                    access_date=str(raw["access_date"]),
                    source_url=str(raw["source_url"]),
                    record_id=str(raw["record_id"]),
                    local_path=_manifest_local_path(manifest_path, raw["local_path"]),
                    declared_sha256=str(raw["declared_sha256"]).lower(),
                    declared_sha256_origin=str(raw["declared_sha256_origin"]),
                    observed_sha256=str(raw["observed_sha256"]).lower(),
                    included=str(raw["included"]).lower() == "true",
                    exclusion_reason=str(raw["exclusion_reason"]),
                )
            )
    return rows


def manifest_records(rows: list[ManifestRow]) -> list[str]:
    return sorted(
        {row.record_id for row in rows if row.record_id != "_metadata" and row.included}
    )


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def validate_manifest(path: str | Path) -> ManifestValidation:
    manifest_path = Path(path).resolve(strict=True)
    with manifest_path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames != MANIFEST_COLUMNS:
            raise ValueError(
                f"Unexpected manifest columns in {manifest_path}: {reader.fieldnames}"
            )
        raw_rows = [dict(row) for row in reader]

    state_rows: list[ManifestStateRow] = []
    missing_files: list[str] = []
    checksum_mismatches: list[str] = []
    invalid_metadata: list[str] = []
    checked_file_count = 0
    included_rows: list[tuple[dict[str, str], Path]] = []
    for row_number, row in enumerate(raw_rows, start=2):
        local_path = _manifest_local_path(manifest_path, row.get("local_path", ""))
        reason = _metadata_reason(row)
        if reason:
            state = "invalid_metadata"
            invalid_metadata.append(f"row {row_number}: {reason}")
            actual = ""
        elif row["included"].lower() != "true":
            state = "declared"
            actual = ""
        elif not local_path.is_file():
            state = "missing"
            actual = ""
            missing_files.append(local_path.as_posix())
            included_rows.append((row, local_path))
        else:
            included_rows.append((row, local_path))
            checked_file_count += 1
            actual = sha256_file(local_path)
            declared = row["declared_sha256"].lower()
            observed = row["observed_sha256"].lower()
            if declared:
                if actual != declared:
                    state = "checksum_mismatch"
                    reason = "declared_sha256_mismatch"
                else:
                    state = "verified_upstream"
                    reason = ""
            elif observed:
                if actual != observed:
                    state = "checksum_mismatch"
                    reason = "observed_sha256_drift"
                else:
                    state = "present_local_hash"
                    reason = ""
            else:
                state = "present_unverified"
                reason = ""
            if state == "checksum_mismatch":
                checksum_mismatches.append(local_path.as_posix())
        state_rows.append(
            ManifestStateRow(
                record_id=str(row.get("record_id", "")),
                local_path=local_path.as_posix(),
                state=state,
                actual_sha256=actual,
                reason=reason,
            )
        )

    missing_record_files: list[str] = []
    by_record: dict[str, set[str]] = {}
    for row, local_path in included_rows:
        record_id = str(row["record_id"])
        if record_id == "_metadata":
            continue
        by_record.setdefault(record_id, set()).add(local_path.suffix)
    for record_id, suffixes in by_record.items():
        for suffix in (".dat", ".hea", ".ecg"):
            if suffix not in suffixes:
                missing_record_files.append(f"{record_id}{suffix}")

    return ManifestValidation(
        row_count=len(raw_rows),
        record_count=len(by_record),
        checked_file_count=checked_file_count,
        missing_files=tuple(missing_files),
        checksum_mismatches=tuple(checksum_mismatches),
        missing_record_files=tuple(sorted(missing_record_files)),
        invalid_metadata=tuple(invalid_metadata),
        row_states=tuple(state_rows),
    )
