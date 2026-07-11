from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from physio_signal_lab.features.hrv_time import (
    hrv_to_dict,
    time_domain_hrv_from_intervals,
)
from physio_signal_lab.features.hrv_frequency import (
    frequency_domain_hrv,
    frequency_resolution_sufficient,
    frequency_to_dict,
)
from physio_signal_lab.io.fantasia import load_record


def reference_intervals_for_record(
    record_id: str,
    raw_dir: str | Path,
    *,
    normal_symbols: set[str],
    valid_rr_min_ms: float,
    valid_rr_max_ms: float,
) -> pd.DataFrame:
    record = load_record(record_id, raw_dir)
    samples = record.reference_peak_samples
    symbols = np.asarray(record.annotation_symbols, dtype=object)
    if samples.size != symbols.size:
        raise ValueError(f"Annotation sample/symbol length mismatch: {record_id}")
    if samples.size < 2:
        raise ValueError(f"Record has fewer than two annotations: {record_id}")

    start_samples = samples[:-1]
    end_samples = samples[1:]
    start_symbols = symbols[:-1]
    end_symbols = symbols[1:]
    rr_ms = (end_samples - start_samples).astype(np.float64) * 1000.0
    rr_ms /= record.sampling_rate_hz
    normal_endpoint = np.isin(start_symbols, list(normal_symbols)) & np.isin(
        end_symbols, list(normal_symbols)
    )
    valid_duration = (rr_ms >= valid_rr_min_ms) & (rr_ms <= valid_rr_max_ms)
    is_nn = normal_endpoint & valid_duration

    exclusion_reason = np.full(samples.size - 1, "", dtype=object)
    exclusion_reason[~normal_endpoint] = "non_normal_endpoint"
    exclusion_reason[normal_endpoint & ~valid_duration] = "invalid_rr_duration"

    return pd.DataFrame(
        {
            "record_id": record.record_id,
            "cohort": record.cohort,
            "age": record.age,
            "sex": record.sex,
            "interval_index": np.arange(samples.size - 1, dtype=np.int64),
            "left_beat_index": np.arange(samples.size - 1, dtype=np.int64),
            "right_beat_index": np.arange(1, samples.size, dtype=np.int64),
            "start_sample": start_samples,
            "end_sample": end_samples,
            "start_time_s": start_samples / record.sampling_rate_hz,
            "end_time_s": end_samples / record.sampling_rate_hz,
            "rr_ms": rr_ms,
            "start_symbol": start_symbols,
            "end_symbol": end_symbols,
            "is_nn": is_nn,
            "exclusion_reason": exclusion_reason,
            "correction_flag": "none",
            "provenance": "fantasia_ecg_reference_annotation",
        }
    )


def build_reference_intervals(
    record_ids: list[str],
    raw_dir: str | Path,
    *,
    normal_symbols: set[str],
    valid_rr_min_ms: float,
    valid_rr_max_ms: float,
) -> pd.DataFrame:
    frames = [
        reference_intervals_for_record(
            record_id,
            raw_dir,
            normal_symbols=normal_symbols,
            valid_rr_min_ms=valid_rr_min_ms,
            valid_rr_max_ms=valid_rr_max_ms,
        )
        for record_id in record_ids
    ]
    return pd.concat(frames, ignore_index=True)


def right_closed_window_index(
    end_time_s: np.ndarray, *, window_seconds: float
) -> np.ndarray:
    """Assign interval end times to windows of the form ``(start, end]``.

    The first window additionally contains time zero.  Thus an interval ending
    exactly at 300 seconds belongs to window 0, not window 1.
    """
    if not np.isfinite(window_seconds) or window_seconds <= 0:
        raise ValueError("window_seconds must be finite and positive")
    end_times = np.asarray(end_time_s, dtype=np.float64)
    if end_times.ndim != 1:
        raise ValueError("end_time_s must be one-dimensional")
    if not np.isfinite(end_times).all() or np.any(end_times < 0):
        raise ValueError("end_time_s must be finite and non-negative")
    indices = np.ceil(end_times / window_seconds).astype(np.int64) - 1
    return np.maximum(indices, 0)


def contiguous_nn_segments(
    intervals: pd.DataFrame,
    *,
    max_bridge_gap_s: float = 0.0,
) -> list[pd.DataFrame]:
    required = {
        "interval_index",
        "start_time_s",
        "end_time_s",
        "rr_ms",
        "is_nn",
    }
    missing = sorted(required - set(intervals.columns))
    if missing:
        raise ValueError(f"missing_frequency_columns:{','.join(missing)}")
    if not np.isfinite(max_bridge_gap_s) or max_bridge_gap_s < 0:
        raise ValueError("invalid_max_bridge_gap")

    ordered = intervals.sort_values("interval_index", kind="stable").copy()
    raw_indices = ordered["interval_index"].to_numpy()
    indices = raw_indices.astype(np.int64)
    if not np.array_equal(raw_indices, indices):
        raise ValueError("non_integer_interval_index")
    if len(np.unique(indices)) != len(indices):
        raise ValueError("duplicate_interval_index")

    starts = ordered["start_time_s"].to_numpy(dtype=np.float64)
    ends = ordered["end_time_s"].to_numpy(dtype=np.float64)
    rr_ms = ordered["rr_ms"].to_numpy(dtype=np.float64)
    if not np.isfinite(starts).all() or not np.isfinite(ends).all():
        raise ValueError("nonfinite_timestamp")
    if not np.isfinite(rr_ms).all() or np.any(rr_ms <= 0):
        raise ValueError("invalid_interval_duration")
    if np.any(ends <= starts):
        raise ValueError("nonpositive_timestamp_duration")
    if len(ordered) > 1:
        if np.any(np.diff(starts) <= 0) or np.any(np.diff(ends) <= 0):
            raise ValueError("non_monotonic_timestamps")
        if np.any(starts[1:] < ends[:-1] - 1e-9):
            raise ValueError("overlapping_timestamps")

    nn = ordered[ordered["is_nn"]].copy()
    if nn.empty:
        return []
    correction = (
        nn["correction_flag"].fillna("none").astype(str).str.lower().to_numpy()
        if "correction_flag" in nn
        else np.full(len(nn), "none", dtype=object)
    )
    nn_indices = nn["interval_index"].to_numpy(dtype=np.int64)
    nn_starts = nn["start_time_s"].to_numpy(dtype=np.float64)
    nn_ends = nn["end_time_s"].to_numpy(dtype=np.float64)

    split_before = np.zeros(len(nn), dtype=bool)
    split_before[0] = True
    for position in range(1, len(nn)):
        gap_s = nn_starts[position] - nn_ends[position - 1]
        split_before[position] = bool(
            nn_indices[position] != nn_indices[position - 1] + 1
            or gap_s > max_bridge_gap_s + 1e-9
            or correction[position] not in {"", "none"}
            or correction[position - 1] not in {"", "none"}
        )
    run_ids = np.cumsum(split_before) - 1
    segmented = nn.assign(_segment_id=run_ids)
    return [
        segment.drop(columns="_segment_id").copy()
        for _, segment in segmented.groupby("_segment_id", sort=True)
    ]


def _segment_duration_s(segment: pd.DataFrame) -> float:
    return float(segment["end_time_s"].iloc[-1] - segment["start_time_s"].iloc[0])


def _select_longest_segment(segments: list[pd.DataFrame]) -> pd.DataFrame | None:
    if not segments:
        return None
    return max(
        segments,
        key=lambda segment: (
            _segment_duration_s(segment),
            len(segment),
            -float(segment["start_time_s"].iloc[0]),
        ),
    )


def window_metrics(intervals: pd.DataFrame, *, window_seconds: float) -> pd.DataFrame:
    rows = []
    for record_id, group in intervals.groupby("record_id", sort=True):
        window_index = right_closed_window_index(
            group["end_time_s"].to_numpy(dtype=np.float64),
            window_seconds=window_seconds,
        )
        group = group.assign(window_index=window_index)
        for idx, window in group.groupby("window_index", sort=True):
            total = int(len(window))
            nn = window[window["is_nn"]]
            metrics = time_domain_hrv_from_intervals(window)
            start_s = float(idx * window_seconds)
            row = {
                "record_id": record_id,
                "cohort": window["cohort"].iloc[0],
                "age": int(window["age"].iloc[0]),
                "sex": window["sex"].iloc[0],
                "window_index": int(idx),
                "window_start_s": start_s,
                "window_end_s": start_s + window_seconds,
                "total_intervals": total,
                "nn_intervals": int(len(nn)),
                "excluded_intervals": total - int(len(nn)),
                "valid_fraction": int(len(nn)) / total if total else np.nan,
            }
            row.update(hrv_to_dict(metrics))
            rows.append(row)
    return pd.DataFrame(rows)


def frequency_window_metrics(
    intervals: pd.DataFrame,
    *,
    window_seconds: float,
    interpolation_hz: float,
    nperseg_seconds: float,
    lf_band: tuple[float, float],
    hf_band: tuple[float, float],
    lomb_frequency_grid_hz: np.ndarray,
    min_nn_intervals: int,
    min_selected_segment_duration_s: float,
    max_bridge_gap_s: float,
    policy_version: str,
    segment_policy: str = "longest_contiguous_nn",
) -> pd.DataFrame:
    if segment_policy != "longest_contiguous_nn":
        raise ValueError(f"Unsupported frequency segment policy: {segment_policy}")
    if (
        not np.isfinite(min_selected_segment_duration_s)
        or min_selected_segment_duration_s <= 0
    ):
        raise ValueError("min_selected_segment_duration_s must be finite and positive")
    rows = []
    for record_id, group in intervals.groupby("record_id", sort=True):
        window_index = right_closed_window_index(
            group["end_time_s"].to_numpy(dtype=np.float64),
            window_seconds=window_seconds,
        )
        group = group.assign(window_index=window_index)
        for idx, window in group.groupby("window_index", sort=True):
            start_s = float(idx * window_seconds)
            total = int(len(window))
            nn_count = int(window["is_nn"].sum())
            observed_start = float(window["start_time_s"].min())
            observed_end = float(window["end_time_s"].max())
            invalid_reason = ""
            try:
                segments = contiguous_nn_segments(
                    window,
                    max_bridge_gap_s=max_bridge_gap_s,
                )
            except ValueError as exc:
                segments = []
                invalid_reason = str(exc)
            selected = _select_longest_segment(segments)
            segment_durations = [_segment_duration_s(segment) for segment in segments]
            gaps = [
                float(
                    segments[position]["start_time_s"].iloc[0]
                    - segments[position - 1]["end_time_s"].iloc[-1]
                )
                for position in range(1, len(segments))
            ]
            selected_duration = (
                _segment_duration_s(selected) if selected is not None else 0.0
            )
            selected_count = int(len(selected)) if selected is not None else 0
            accepted_bridge_count = (
                int(
                    np.count_nonzero(
                        selected["start_time_s"].to_numpy(dtype=np.float64)[1:]
                        - selected["end_time_s"].to_numpy(dtype=np.float64)[:-1]
                        > 1e-9
                    )
                )
                if selected is not None
                else 0
            )
            if not invalid_reason and selected is None:
                invalid_reason = "no_contiguous_nn_segment"
            if not invalid_reason and selected_count < min_nn_intervals:
                invalid_reason = "insufficient_nn_intervals"
            if (
                not invalid_reason
                and selected_duration < min_selected_segment_duration_s
            ):
                invalid_reason = "insufficient_segment_duration"

            metrics = None
            if not invalid_reason and selected is not None:
                selected_times = selected["end_time_s"].to_numpy(dtype=np.float64)
                if not frequency_resolution_sufficient(
                    selected_times,
                    interpolation_hz=interpolation_hz,
                    nperseg_seconds=nperseg_seconds,
                    lomb_frequency_grid_hz=lomb_frequency_grid_hz,
                    lf_band=lf_band,
                    hf_band=hf_band,
                ):
                    invalid_reason = "insufficient_frequency_resolution"
            if not invalid_reason and selected is not None:
                metrics = frequency_domain_hrv(
                    selected_times,
                    selected["rr_ms"].to_numpy(dtype=np.float64),
                    interpolation_hz=interpolation_hz,
                    nperseg_seconds=nperseg_seconds,
                    lf_band=lf_band,
                    hf_band=hf_band,
                    lomb_frequency_grid_hz=lomb_frequency_grid_hz,
                    min_nn_intervals=min_nn_intervals,
                )
                powers = np.asarray(
                    [
                        metrics.welch_lf_power_ms2,
                        metrics.welch_hf_power_ms2,
                        metrics.lomb_lf_power_norm,
                        metrics.lomb_hf_power_norm,
                    ],
                    dtype=np.float64,
                )
                if not np.isfinite(powers).all():
                    invalid_reason = "nonfinite_band_power"
                elif np.any(powers < 0):
                    invalid_reason = "negative_band_power"
                elif metrics.welch_hf_power_ms2 <= 0 or metrics.lomb_hf_power_norm <= 0:
                    invalid_reason = "nonpositive_hf_power"
            row = {
                "record_id": record_id,
                "cohort": window["cohort"].iloc[0],
                "age": int(window["age"].iloc[0]),
                "sex": window["sex"].iloc[0],
                "window_index": int(idx),
                "window_start_s": start_s,
                "window_end_s": start_s + window_seconds,
                "nominal_window_start_s": start_s,
                "nominal_window_end_s": start_s + window_seconds,
                "nominal_window_duration_s": float(window_seconds),
                "observed_start_s": observed_start,
                "observed_end_s": observed_end,
                "observed_duration_s": observed_end - observed_start,
                "total_intervals": total,
                "nn_intervals": nn_count,
                "nn_coverage_fraction": nn_count / total if total else np.nan,
                "gap_count": max(0, len(segments) - 1),
                "max_gap_s": max(gaps, default=0.0),
                "excluded_duration_proxy_s": float(
                    window.loc[~window["is_nn"], "rr_ms"].sum() / 1000.0
                ),
                "contiguous_segment_count": len(segments),
                "longest_segment_duration_s": max(segment_durations, default=0.0),
                "selected_segment_start_s": (
                    float(selected["start_time_s"].iloc[0])
                    if selected is not None
                    else np.nan
                ),
                "selected_segment_end_s": (
                    float(selected["end_time_s"].iloc[-1])
                    if selected is not None
                    else np.nan
                ),
                "selected_segment_duration_s": selected_duration,
                "selected_segment_intervals": selected_count,
                "accepted_bridged_gap_count": accepted_bridge_count,
                "false_successive_pair_count": 0,
                "frequency_valid": not invalid_reason,
                "frequency_invalid_reason": invalid_reason,
                "frequency_policy_version": str(policy_version),
            }
            if metrics is None:
                row.update(
                    frequency_to_dict(
                        frequency_domain_hrv(
                            np.array([], dtype=np.float64),
                            np.array([], dtype=np.float64),
                            interpolation_hz=interpolation_hz,
                            nperseg_seconds=nperseg_seconds,
                            lf_band=lf_band,
                            hf_band=hf_band,
                            lomb_frequency_grid_hz=lomb_frequency_grid_hz,
                            min_nn_intervals=min_nn_intervals,
                        )
                    )
                )
            else:
                row.update(frequency_to_dict(metrics))
            rows.append(row)
    return pd.DataFrame(rows)
