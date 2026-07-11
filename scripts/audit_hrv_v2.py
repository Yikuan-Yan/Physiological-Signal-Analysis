from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from physio_signal_lab.config import load_config
from physio_signal_lab.features.hrv_frequency import frequency_domain_hrv
from physio_signal_lab.features.rr_nn import (
    contiguous_nn_segments,
    right_closed_window_index,
)


FREQUENCY_METRICS = [
    "welch_lf_power_ms2",
    "welch_hf_power_ms2",
    "welch_lf_hf_ratio",
    "lomb_lf_hf_ratio",
]


def _delta_summary(values: list[float]) -> dict[str, float | int]:
    array = np.asarray(values, dtype=np.float64)
    array = array[np.isfinite(array)]
    return {
        "count": int(array.size),
        "median": float(np.median(array)),
        "max_absolute": float(np.max(np.abs(array))),
    }


def _frequency(
    intervals: pd.DataFrame,
    *,
    config: dict,
    nperseg_seconds: float,
) -> dict[str, float]:
    frequency = config["hrv_frequency"]
    bands = frequency["bands_hz"]
    grid = frequency["lomb_frequency_grid_hz"]
    metrics = frequency_domain_hrv(
        intervals["end_time_s"].to_numpy(dtype=np.float64),
        intervals["rr_ms"].to_numpy(dtype=np.float64),
        interpolation_hz=float(frequency["interpolation_hz"]),
        nperseg_seconds=nperseg_seconds,
        lf_band=(float(bands["lf"][0]), float(bands["lf"][1])),
        hf_band=(float(bands["hf"][0]), float(bands["hf"][1])),
        lomb_frequency_grid_hz=np.linspace(
            float(grid["min"]),
            float(grid["max"]),
            int(grid["count"]),
        ),
        min_nn_intervals=int(frequency["min_nn_intervals"]),
    )
    return {name: float(getattr(metrics, name)) for name in FREQUENCY_METRICS}


def audit(config_path: Path, run_dir: Path) -> dict[str, object]:
    config = load_config(config_path)
    intervals = pd.read_csv("results/hrv/rr_nn/reference_intervals.csv")
    legacy_frequency = pd.read_csv(
        "results/hrv/frequency/frequency_window_metrics.csv"
    )
    v2_frequency = pd.read_csv(run_dir / "frequency/frequency_window_metrics.csv")
    legacy_records = pd.read_csv("results/hrv/frequency/hrv_record_summary.csv")
    v2_records = pd.read_csv(run_dir / "frequency/hrv_record_summary.csv")
    legacy_artifacts = pd.read_csv("results/hrv/artifacts/artifact_summary.csv")
    v2_artifacts = pd.read_csv(run_dir / "artifacts/artifact_summary.csv")

    window_seconds = float(config["rr_nn"]["window_seconds"])
    intervals = intervals.assign(
        window_index=right_closed_window_index(
            intervals["end_time_s"].to_numpy(dtype=np.float64),
            window_seconds=window_seconds,
        )
    )
    interval_windows = {
        (str(record_id), int(window_index)): window
        for (record_id, window_index), window in intervals.groupby(
            ["record_id", "window_index"], sort=True
        )
    }

    segment_effect = {name: [] for name in FREQUENCY_METRICS}
    nperseg_effect = {name: [] for name in FREQUENCY_METRICS}
    accepted = v2_frequency[v2_frequency["frequency_valid"].astype(bool)]
    for _, row in accepted.iterrows():
        window = interval_windows[(str(row["record_id"]), int(row["window_index"]))]
        segments = contiguous_nn_segments(window, max_bridge_gap_s=0.0)
        selected = max(
            segments,
            key=lambda segment: (
                float(
                    segment["end_time_s"].iloc[-1]
                    - segment["start_time_s"].iloc[0]
                ),
                len(segment),
                -float(segment["start_time_s"].iloc[0]),
            ),
        )
        compacted = window[window["is_nn"]].sort_values(
            "interval_index", kind="stable"
        )
        compacted_64 = _frequency(compacted, config=config, nperseg_seconds=64.0)
        selected_64 = _frequency(selected, config=config, nperseg_seconds=64.0)
        for name in FREQUENCY_METRICS:
            segment_effect[name].append(selected_64[name] - compacted_64[name])
            nperseg_effect[name].append(float(row[name]) - selected_64[name])

    legacy_valid = legacy_frequency["welch_lf_power_ms2"].notna()
    v2_valid = v2_frequency["frequency_valid"].astype(bool)
    all_records = set(v2_frequency["record_id"].astype(str))
    v2_valid_records = set(v2_frequency.loc[v2_valid, "record_id"].astype(str))

    record_changes: dict[str, dict[str, float | int]] = {}
    merged_records = legacy_records.merge(
        v2_records, on="record_id", suffixes=("_legacy", "_v2")
    )
    for metric in [f"median_{name}" for name in FREQUENCY_METRICS]:
        delta = (
            merged_records[f"{metric}_v2"]
            - merged_records[f"{metric}_legacy"]
        )
        record_changes[metric] = _delta_summary(delta.tolist())

    threshold_sensitivity = []
    for duration_s in [180.0, 210.0, 240.0, 270.0]:
        for minimum_intervals in [120, 150, 180]:
            eligible = (
                v2_frequency["selected_segment_duration_s"] >= duration_s
            ) & (
                v2_frequency["selected_segment_intervals"] >= minimum_intervals
            )
            threshold_sensitivity.append(
                {
                    "min_duration_s": duration_s,
                    "min_intervals": minimum_intervals,
                    "selection_eligible_windows": int(eligible.sum()),
                    "records_with_eligible_window": int(
                        v2_frequency.loc[eligible, "record_id"].nunique()
                    ),
                }
            )

    artifact_columns = [
        "artifact_type",
        "strategy",
        "rel_error_rmssd_ms_median",
        "rel_error_sdnn_ms_median",
    ]
    legacy_artifact_rows = legacy_artifacts[
        (legacy_artifacts["artifact_rate"] == 0.03)
        & legacy_artifacts["strategy"].isin(
            ["no_correction", "interpolate_flagged_intervals"]
        )
    ][artifact_columns].assign(version="legacy_invalidated")
    v2_artifact_rows = v2_artifacts[
        (v2_artifacts["artifact_rate"] == 0.03)
        & v2_artifacts["strategy"].isin(
            [
                "no_correction",
                "conservative_censoring",
                "oracle_topology_repair",
            ]
        )
    ][artifact_columns].assign(version="v2")

    return {
        "source_run_id": run_dir.name,
        "legacy_valid_frequency_windows": int(legacy_valid.sum()),
        "v2_valid_frequency_windows": int(v2_valid.sum()),
        "valid_window_change": int(v2_valid.sum() - legacy_valid.sum()),
        "legacy_records_with_valid": int(
            legacy_frequency.loc[legacy_valid, "record_id"].nunique()
        ),
        "v2_records_with_valid": len(v2_valid_records),
        "records_losing_all_valid_windows": sorted(all_records - v2_valid_records),
        "invalid_reason_counts": v2_frequency.loc[
            ~v2_valid, "frequency_invalid_reason"
        ].value_counts().to_dict(),
        "gap_burden": {
            "windows_with_multiple_segments": int(
                (v2_frequency["contiguous_segment_count"] > 1).sum()
            ),
            "median_segment_count": float(
                v2_frequency["contiguous_segment_count"].median()
            ),
            "max_segment_count": int(
                v2_frequency["contiguous_segment_count"].max()
            ),
            "max_excluded_duration_proxy_s": float(
                v2_frequency["excluded_duration_proxy_s"].max()
            ),
        },
        "ablation_window_deltas": {
            "segment_effect_selected_minus_compacted_at_64s": {
                name: _delta_summary(values) for name, values in segment_effect.items()
            },
            "nperseg_effect_120s_minus_64s_on_selected_segment": {
                name: _delta_summary(values) for name, values in nperseg_effect.items()
            },
        },
        "record_metric_changes_v2_minus_legacy": record_changes,
        "threshold_selection_sensitivity": threshold_sensitivity,
        "artifact_rate_0_03_relative_error_medians": pd.concat(
            [legacy_artifact_rows, v2_artifact_rows], ignore_index=True
        )
        .sort_values(["artifact_type", "version", "strategy"])
        .to_dict("records"),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Audit HRV v2 before/after changes.")
    parser.add_argument("run_dir", type=Path)
    parser.add_argument("--config", type=Path, default=Path("configs/hrv/core.yaml"))
    args = parser.parse_args()
    print(json.dumps(audit(args.config, args.run_dir), indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
