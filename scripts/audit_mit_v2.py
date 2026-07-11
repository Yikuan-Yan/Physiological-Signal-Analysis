from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import pandas as pd


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _artifact_path(run_dir: Path, recorded_path: str) -> Path:
    recorded = Path(recorded_path)
    run_index = recorded.parts.index(run_dir.name)
    return run_dir / Path(*recorded.parts[run_index + 1 :])


def audit(run_dir: Path) -> dict[str, object]:
    manifest = json.loads((run_dir / "run_manifest.json").read_text(encoding="utf-8"))
    verified = 0
    for artifact in manifest["result_artifacts"]:
        path = _artifact_path(run_dir, artifact["path"])
        if (
            path.stat().st_size != artifact["bytes"]
            or _sha256(path) != artifact["sha256"]
        ):
            raise RuntimeError(f"Manifest mismatch: {path}")
        verified += 1

    identity_tables = []
    for path in sorted(run_dir.glob("*.csv")):
        frame = pd.read_csv(path)
        if set(frame["run_id"].astype(str)) != {run_dir.name}:
            raise RuntimeError(f"Mixed run identity: {path.name}")
        if set(frame["config_sha256"].astype(str)) != {
            manifest["config_source"]["sha256"]
        }:
            raise RuntimeError(f"Mixed config identity: {path.name}")
        identity_tables.append(path.name)
    manual_samples = pd.read_parquet(run_dir / "manual_validation_samples.parquet")
    if set(manual_samples["run_id"].astype(str)) != {run_dir.name}:
        raise RuntimeError("Mixed run identity: manual_validation_samples.parquet")

    epochs = pd.read_csv(run_dir / "annotation_epochs.csv")
    shifted = epochs["annotation_sequence_index"] != epochs["absolute_epoch_index"]
    shifted_records = sorted(epochs.loc[shifted, "record_id"].unique().tolist())
    shift = epochs["absolute_epoch_index"] - epochs["annotation_sequence_index"]

    legacy_respiratory = pd.read_csv(
        "results/mit_bih_psg/complete_record_respiratory_metrics.csv"
    )
    respiratory = pd.read_csv(run_dir / "respiratory_metrics.csv")
    respiratory_comparison = legacy_respiratory.merge(respiratory, on="record_id")
    burden_delta = (
        respiratory_comparison["annotation_event_burden_per_hour_proxy"]
        - respiratory_comparison["ahi_style_events_per_sleep_hour"]
    )

    legacy_oxygen = pd.read_csv(
        "results/mit_bih_psg/complete_record_oxygen_metrics.csv"
    )
    oxygen = pd.read_csv(run_dir / "oxygen_proxy_metrics.csv")
    oxygen_comparison = legacy_oxygen.merge(oxygen, on="record_id")
    oxygen_deltas: dict[str, dict[str, float | int]] = {}
    for threshold in [3, 4]:
        legacy_column = f"sleep_odi_{threshold}pct_events_per_hour"
        v2_column = f"sleep_desaturation_{threshold}pct_events_per_valid_hour_v2_proxy"
        finite = oxygen_comparison[[legacy_column, v2_column]].dropna()
        delta = finite[v2_column] - finite[legacy_column]
        oxygen_deltas[f"{threshold}pct"] = {
            "records": int(len(delta)),
            "median_delta_v2_minus_legacy": float(delta.median()),
            "min_delta_v2_minus_legacy": float(delta.min()),
            "max_delta_v2_minus_legacy": float(delta.max()),
            "max_absolute_delta": float(delta.abs().max()),
        }

    quality = pd.read_csv(run_dir / "channel_quality_summary.csv")
    quality_windows = pd.read_csv(run_dir / "channel_quality_windows.csv")
    oxygen_review = pd.read_csv(run_dir / "oxygen_artifact_review.csv")
    manual = pd.read_csv(run_dir / "manual_validation_index.csv")
    forbidden_columns = {
        "epoch_index",
        "ahi_style_events_per_sleep_hour",
        "ahi_style_learning_severity",
        "screen_positive",
        "clinical_priority",
    }
    emitted_columns = set(epochs) | set(respiratory) | set(oxygen)
    forbidden_emitted = sorted(forbidden_columns.intersection(emitted_columns))
    if forbidden_emitted:
        raise RuntimeError(f"Forbidden legacy fields emitted: {forbidden_emitted}")

    oxygen_available = oxygen[oxygen["oxygen_status"] == "available"]
    return {
        "run_id": run_dir.name,
        "manifest_artifacts_verified": verified,
        "identity_csv_tables_verified": len(identity_tables),
        "identity_parquet_tables_verified": 1,
        "records": int(epochs["record_id"].nunique()),
        "epoch_coordinate_correction": {
            "shifted_records": shifted_records,
            "shifted_epoch_rows": int(shifted.sum()),
            "maximum_absolute_epoch_offset": int(shift.abs().max()),
            "maximum_grid_error_seconds": float(
                epochs["grid_alignment_error_seconds"].abs().max()
            ),
        },
        "respiratory_proxy_migration": {
            "records_compared": int(len(respiratory_comparison)),
            "maximum_absolute_numeric_burden_change": float(burden_delta.abs().max()),
            "proxy_bin_counts": respiratory["proxy_burden_bin"]
            .value_counts()
            .to_dict(),
            "forbidden_legacy_fields_emitted": forbidden_emitted,
        },
        "whole_record_channel_qc": {
            "channels": int(len(quality)),
            "windows": int(len(quality_windows)),
            "records": int(quality["record_id"].nunique()),
            "status_counts": quality["qc_status"].value_counts().to_dict(),
            "maximum_longest_dropout_seconds": float(
                quality["longest_dropout_seconds"].max()
            ),
        },
        "oxygen_proxy": {
            "available_records": oxygen_available["record_id"].astype(str).tolist(),
            "all_scaling_statuses": sorted(oxygen["scaling_status"].unique().tolist()),
            "valid_fraction_pct_minimum": float(
                oxygen_available["valid_fraction_pct"].min()
            ),
            "artifact_review_status_counts": oxygen_review["oxygen_review_status"]
            .value_counts()
            .to_dict(),
            "rate_changes": oxygen_deltas,
        },
        "manual_implementation_validation": {
            "windows": int(len(manual)),
            "strata": manual["stratum"].astype(str).tolist(),
            "decision_counts": manual["review_decision"].value_counts().to_dict(),
            "sample_rows": int(len(manual_samples)),
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Audit MIT-BIH exploratory proxy v2.")
    parser.add_argument("run_dir", type=Path)
    args = parser.parse_args()
    print(json.dumps(audit(args.run_dir), indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
