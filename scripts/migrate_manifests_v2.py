from __future__ import annotations

import csv
import os
from pathlib import Path

from physio_signal_lab.manifest import MANIFEST_COLUMNS, MANIFEST_SCHEMA_VERSION


MANIFESTS = [
    Path("data/manifests/fantasia.csv"),
    Path("data/manifests/sleep_edf.csv"),
    Path("data/manifests/mit_bih_psg.csv"),
]


def migrate(path: Path) -> None:
    with path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        rows = [dict(row) for row in reader]
        old_columns = reader.fieldnames or []
    if old_columns == MANIFEST_COLUMNS:
        return
    if "sha256" not in old_columns:
        raise ValueError(f"Unsupported manifest schema: {path}: {old_columns}")
    migrated = []
    for row in rows:
        old_local = Path(row["local_path"])
        if not old_local.is_absolute():
            old_local = Path.cwd() / old_local
        relative_local = os.path.relpath(old_local.resolve(), path.parent.resolve())
        migrated.append(
            {
                "schema_version": MANIFEST_SCHEMA_VERSION,
                "dataset": row["dataset"],
                "version": row["version"],
                "doi": row["doi"],
                "license": row["license"],
                "access_date": row["access_date"],
                "source_url": row["source_url"],
                "record_id": row["record_id"],
                "local_path": Path(relative_local).as_posix(),
                "declared_sha256": "",
                "declared_sha256_origin": "",
                "observed_sha256": row["sha256"],
                "included": row["included"],
                "exclusion_reason": row["exclusion_reason"],
            }
        )
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(
            handle, fieldnames=MANIFEST_COLUMNS, lineterminator="\n"
        )
        writer.writeheader()
        writer.writerows(migrated)


def main() -> None:
    for manifest in MANIFESTS:
        migrate(manifest)


if __name__ == "__main__":
    main()
