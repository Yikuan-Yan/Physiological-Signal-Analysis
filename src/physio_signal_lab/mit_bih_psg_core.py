from __future__ import annotations

from copy import deepcopy
import json
from pathlib import Path
from typing import Any

import pandas as pd

from physio_signal_lab.mit_bih_psg import run_mit_bih_psg_respiratory_pilot
from physio_signal_lab.provenance import (
    build_run_manifest,
    canonical_json_sha256,
    sha256_file,
)


CSV_OUTPUTS = {
    "annotation_epochs_csv": "annotation_epochs.csv",
    "respiratory_metrics_csv": "respiratory_metrics.csv",
    "source_alignment_csv": "source_comparison.csv",
    "oxygen_metrics_csv": "oxygen_proxy_metrics.csv",
    "oxygen_artifact_review_csv": "oxygen_artifact_review.csv",
    "dataset_readiness_csv": "dataset_readiness.csv",
    "event_windows_csv": "event_windows.csv",
    "figure_name_mapping_csv": "figure_name_mapping.csv",
    "manual_validation_index_csv": "manual_validation_index.csv",
    "channel_quality_csv": "channel_quality_summary.csv",
    "channel_quality_windows_csv": "channel_quality_windows.csv",
    "exploratory_indicators_csv": "exploratory_indicators.csv",
}


def _add_identity(path: Path, *, run_id: str, config_sha256: str) -> None:
    frame = pd.read_csv(path)
    frame["run_id"] = run_id
    frame["config_sha256"] = config_sha256
    frame.to_csv(path, index=False)


def _validate_outputs(
    pending: Path,
    *,
    expected_records: list[str],
    grid_tolerance_seconds: float,
) -> None:
    epochs = pd.read_csv(pending / "annotation_epochs.csv")
    forbidden_epoch_columns = {"epoch_index", "sample", "epoch_seconds"}
    if forbidden_epoch_columns.intersection(epochs.columns):
        raise RuntimeError("Deprecated MIT epoch coordinate columns were emitted")
    expected_absolute = (
        epochs["onset_seconds"] / epochs["epoch_duration_seconds"]
    ).round()
    if not (expected_absolute.astype(int) == epochs["absolute_epoch_index"]).all():
        raise RuntimeError("MIT absolute epoch invariant failed")
    if (epochs["grid_alignment_error_seconds"].abs() > grid_tolerance_seconds).any():
        raise RuntimeError("MIT annotation grid tolerance invariant failed")

    respiratory = pd.read_csv(pending / "respiratory_metrics.csv")
    forbidden_respiratory = {
        "ahi_style_events_per_sleep_hour",
        "ahi_style_learning_severity",
        "screen_positive",
        "clinical_priority",
    }
    if forbidden_respiratory.intersection(respiratory.columns):
        raise RuntimeError("Clinical-like respiratory fields were emitted")
    required_proxy = {
        "annotation_event_burden_per_hour_proxy",
        "proxy_denominator_hours",
        "proxy_burden_bin",
        "proxy_limitations",
    }
    if not required_proxy.issubset(respiratory.columns):
        raise RuntimeError("Respiratory proxy schema is incomplete")

    quality = pd.read_csv(pending / "channel_quality_summary.csv")
    windows = pd.read_csv(pending / "channel_quality_windows.csv")
    required_quality = {
        "valid_fraction",
        "missing_fraction",
        "flatline_fraction",
        "clipped_fraction",
        "longest_dropout_seconds",
        "dynamic_range_p05",
        "dynamic_range_p50",
        "dynamic_range_p95",
        "window_count",
        "qc_status",
        "qc_reason",
    }
    if not required_quality.issubset(quality.columns):
        raise RuntimeError("Whole-record channel QC schema is incomplete")
    for record_id in expected_records:
        record_windows = windows[windows["record_id"] == record_id]
        record_summary = quality[quality["record_id"] == record_id]
        if record_windows.empty or record_summary.empty:
            raise RuntimeError(f"Missing whole-record QC for {record_id}")
        observed = record_windows.groupby("channel_name")["window_index"].nunique()
        expected = record_summary.set_index("channel_name")["window_count"]
        if not observed.sort_index().equals(expected.sort_index()):
            raise RuntimeError(f"QC window summary mismatch for {record_id}")

    oxygen = pd.read_csv(pending / "oxygen_proxy_metrics.csv")
    if not set(oxygen["scaling_status"]).issubset({"confirmed", "unavailable"}):
        raise RuntimeError("Ambiguous SpO2 scaling entered a quantitative run")
    unscoped_oxygen = [
        column
        for column in oxygen.columns
        if ("desaturation" in column or "time_below" in column or "spo2_pct" in column)
        and not column.endswith("_proxy")
        and column
        not in {
            "desaturation_rule_version",
            "desaturation_baseline_window_seconds",
            "desaturation_min_duration_seconds",
            "desaturation_recovery_pct",
            "desaturation_recovery_window_seconds",
            "desaturation_refractory_seconds",
            "desaturation_merge_gap_seconds",
        }
    ]
    if unscoped_oxygen:
        raise RuntimeError(f"Unscoped oxygen fields: {unscoped_oxygen}")

    manual = pd.read_csv(pending / "manual_validation_index.csv")
    if len(expected_records) >= 18:
        if (
            len(manual) != 5
            or manual["review_decision"].str.startswith("pending").any()
        ):
            raise RuntimeError("Manual implementation-validation subset is incomplete")
        required_strata = {
            "clean_oxygen_candidate",
            "high_oxygen_artifact_candidate",
            "nonzero_annotation_onset",
            "low_annotation_burden_no_event",
            "high_annotation_burden_with_oxygen",
        }
        if set(manual["stratum"]) != required_strata:
            raise RuntimeError("Manual implementation-validation strata are incomplete")


def run_mit_bih_psg_core(
    config: dict[str, Any],
    *,
    config_path: str | Path,
    run_root: str | Path,
    records: list[str] | None = None,
) -> Path:
    selected_records = records or list(config["selection"]["default_records"])
    manifest = build_run_manifest(
        command=[
            "physio-signal-lab",
            "run-mit-bih-psg-core",
            "--config",
            str(config_path),
            "--run-root",
            str(run_root),
        ],
        config_source_path=config_path,
        input_manifest_path=config["dataset"]["manifest"],
        dataset_tag="mit-bih-psg-exploratory-proxy-v2",
    )
    if manifest["code_dirty"]:
        raise RuntimeError("Controlled MIT-BIH runs require a clean git worktree")
    run_id = str(manifest["run_id"])
    config_sha256 = str(manifest["config_source"]["sha256"])
    final_dir = Path(run_root) / run_id
    pending = Path(run_root) / f".{run_id}.pending"
    if final_dir.exists() or pending.exists():
        raise FileExistsError(final_dir)
    pending.mkdir(parents=True)

    resolved = deepcopy(config)
    for key, name in CSV_OUTPUTS.items():
        resolved["outputs"][key] = (pending / name).as_posix()
    resolved["outputs"]["manual_validation_samples_parquet"] = (
        pending / "manual_validation_samples.parquet"
    ).as_posix()
    resolved["outputs"]["report_md"] = (pending / "report.md").as_posix()
    resolved["outputs"]["dataset_decision_md"] = (
        pending / "dataset_decision.md"
    ).as_posix()
    resolved["outputs"]["event_plot_dir"] = (pending / "figures").as_posix()

    run_mit_bih_psg_respiratory_pilot(
        resolved,
        records=selected_records,
        output_prefix=None,
    )
    for name in CSV_OUTPUTS.values():
        _add_identity(pending / name, run_id=run_id, config_sha256=config_sha256)
    samples_path = pending / "manual_validation_samples.parquet"
    samples = pd.read_parquet(samples_path)
    samples["run_id"] = run_id
    samples["config_sha256"] = config_sha256
    samples.to_parquet(samples_path, index=False)
    for name in ["report.md", "dataset_decision.md"]:
        path = pending / name
        text = path.read_text(encoding="utf-8")
        path.write_text(
            f"Run ID: `{run_id}`\n\nConfig SHA-256: `{config_sha256}`\n\n{text}",
            encoding="utf-8",
            newline="\n",
        )

    _validate_outputs(
        pending,
        expected_records=selected_records,
        grid_tolerance_seconds=float(config["annotations"]["grid_tolerance_seconds"]),
    )
    json_ready_config = json.loads(json.dumps(config, default=str))
    manifest["config_resolved_sha256"] = canonical_json_sha256(json_ready_config)
    manifest["result_artifacts"] = [
        {
            "schema_version": "1.0",
            "path": (final_dir / path.relative_to(pending)).resolve().as_posix(),
            "sha256": sha256_file(path),
            "bytes": path.stat().st_size,
        }
        for path in sorted(item for item in pending.rglob("*") if item.is_file())
    ]
    manifest["validation_status"] = "pass"
    (pending / "run_manifest.json").write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    pending.rename(final_dir)
    return final_dir
