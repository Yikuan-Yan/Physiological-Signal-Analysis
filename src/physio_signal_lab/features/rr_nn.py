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


def right_closed_window_index(end_time_s: np.ndarray, *, window_seconds: float) -> np.ndarray:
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
) -> pd.DataFrame:
    rows = []
    for record_id, group in intervals.groupby("record_id", sort=True):
        window_index = np.floor(
            group["end_time_s"].to_numpy() / window_seconds
        ).astype(int)
        group = group.assign(window_index=window_index)
        for idx, window in group.groupby("window_index", sort=True):
            nn = window[window["is_nn"]]
            metrics = frequency_domain_hrv(
                nn["end_time_s"].to_numpy(dtype=np.float64),
                nn["rr_ms"].to_numpy(dtype=np.float64),
                interpolation_hz=interpolation_hz,
                nperseg_seconds=nperseg_seconds,
                lf_band=lf_band,
                hf_band=hf_band,
                lomb_frequency_grid_hz=lomb_frequency_grid_hz,
                min_nn_intervals=min_nn_intervals,
            )
            start_s = float(idx * window_seconds)
            row = {
                "record_id": record_id,
                "cohort": window["cohort"].iloc[0],
                "age": int(window["age"].iloc[0]),
                "sex": window["sex"].iloc[0],
                "window_index": int(idx),
                "window_start_s": start_s,
                "window_end_s": start_s + window_seconds,
            }
            row.update(frequency_to_dict(metrics))
            rows.append(row)
    return pd.DataFrame(rows)
