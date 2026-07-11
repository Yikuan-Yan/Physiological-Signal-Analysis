from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd


@dataclass(frozen=True)
class TimeDomainHrv:
    n_intervals: int
    n_successive_pairs: int
    mean_nn_ms: float
    sdnn_ms: float
    rmssd_ms: float
    pnn50_fraction: float


def finite_1d(values: np.ndarray, *, name: str) -> np.ndarray:
    array = np.asarray(values, dtype=np.float64)
    if array.ndim != 1:
        raise ValueError(f"{name} must be one-dimensional")
    return array[np.isfinite(array)]


def time_domain_hrv(
    interval_ms: np.ndarray,
    *,
    valid_mask: np.ndarray | None = None,
    interval_index: np.ndarray | None = None,
) -> TimeDomainHrv:
    intervals = np.asarray(interval_ms, dtype=np.float64)
    if intervals.ndim != 1:
        raise ValueError("interval_ms must be one-dimensional")
    if valid_mask is None:
        valid = np.ones(intervals.shape, dtype=bool)
    else:
        valid = np.asarray(valid_mask, dtype=bool)
        if valid.shape != intervals.shape:
            raise ValueError("valid_mask must match interval_ms shape")
    valid = valid & np.isfinite(intervals)
    if np.any(intervals[valid] <= 0):
        raise ValueError("valid NN intervals must be positive")

    if interval_index is None:
        indices = np.arange(intervals.size, dtype=np.int64)
    else:
        raw_indices = np.asarray(interval_index)
        if raw_indices.ndim != 1 or raw_indices.shape != intervals.shape:
            raise ValueError("interval_index must match interval_ms shape")
        indices = raw_indices.astype(np.int64)
        if not np.array_equal(raw_indices, indices):
            raise ValueError("interval_index values must be integers")

    nn = intervals[valid]
    n = int(nn.size)
    if n == 0:
        return TimeDomainHrv(n, 0, np.nan, np.nan, np.nan, np.nan)

    mean_nn = float(np.mean(nn))
    sdnn = float(np.std(nn, ddof=1)) if n >= 2 else np.nan
    pair_mask = valid[:-1] & valid[1:] & (np.diff(indices) == 1)
    diff = np.diff(intervals)[pair_mask]
    n_pairs = int(diff.size)
    if diff.size:
        rmssd = float(np.sqrt(np.mean(diff * diff)))
        pnn50_fraction = float(np.mean(np.abs(diff) > 50.0))
    else:
        rmssd = np.nan
        pnn50_fraction = np.nan
    return TimeDomainHrv(
        n,
        n_pairs,
        mean_nn,
        sdnn,
        rmssd,
        pnn50_fraction,
    )


def time_domain_hrv_from_intervals(intervals: pd.DataFrame) -> TimeDomainHrv:
    required = {"interval_index", "rr_ms", "is_nn"}
    missing = sorted(required - set(intervals.columns))
    if missing:
        raise ValueError(f"Missing interval columns: {missing}")
    ordered = intervals.sort_values("interval_index", kind="stable")
    if ordered["interval_index"].duplicated().any():
        raise ValueError("interval_index values must be unique")
    return time_domain_hrv(
        ordered["rr_ms"].to_numpy(dtype=np.float64),
        valid_mask=ordered["is_nn"].to_numpy(dtype=bool),
        interval_index=ordered["interval_index"].to_numpy(dtype=np.int64),
    )


def hrv_to_dict(metrics: TimeDomainHrv, *, prefix: str = "") -> dict[str, float | int]:
    return {
        f"{prefix}n_intervals": metrics.n_intervals,
        f"{prefix}n_successive_pairs": metrics.n_successive_pairs,
        f"{prefix}mean_nn_ms": metrics.mean_nn_ms,
        f"{prefix}sdnn_ms": metrics.sdnn_ms,
        f"{prefix}rmssd_ms": metrics.rmssd_ms,
        f"{prefix}pnn50_fraction": metrics.pnn50_fraction,
    }


def flagged_interpolate(
    interval_ms: np.ndarray, invalid_mask: np.ndarray
) -> np.ndarray:
    intervals = np.asarray(interval_ms, dtype=np.float64)
    if intervals.ndim != 1:
        raise ValueError("interval_ms must be one-dimensional")
    mask = np.asarray(invalid_mask, dtype=bool)
    if intervals.shape != mask.shape:
        raise ValueError("interval_ms and invalid_mask must have the same shape")
    mask = mask | ~np.isfinite(intervals)
    if not mask.any():
        return intervals.copy()
    if mask.all():
        return np.array([], dtype=np.float64)

    repaired = intervals.copy()
    x = np.arange(intervals.size, dtype=np.float64)
    repaired[mask] = np.interp(x[mask], x[~mask], intervals[~mask])
    return repaired
