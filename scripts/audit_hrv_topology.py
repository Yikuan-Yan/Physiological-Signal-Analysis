from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from physio_signal_lab.features.hrv_time import (
    time_domain_hrv,
    time_domain_hrv_from_intervals,
)
from physio_signal_lab.features.rr_nn import right_closed_window_index


def audit_topology(path: Path, *, window_seconds: float) -> dict[str, object]:
    intervals = pd.read_csv(path)
    old_window = np.floor(
        intervals["end_time_s"].to_numpy(dtype=np.float64) / window_seconds
    ).astype(np.int64)
    new_window = right_closed_window_index(
        intervals["end_time_s"].to_numpy(dtype=np.float64),
        window_seconds=window_seconds,
    )
    intervals = intervals.assign(_window=new_window)

    false_pairs: list[int] = []
    old_pair_counts: list[int] = []
    new_pair_counts: list[int] = []
    rmssd_deltas: list[float] = []
    pnn50_deltas: list[float] = []
    for _, window in intervals.groupby(["record_id", "_window"], sort=True):
        valid = window[window["is_nn"]].sort_values("interval_index", kind="stable")
        old = time_domain_hrv(valid["rr_ms"].to_numpy(dtype=np.float64))
        new = time_domain_hrv_from_intervals(window)
        indices = valid["interval_index"].to_numpy(dtype=np.int64)
        false_pairs.append(int(np.count_nonzero(np.diff(indices) != 1)))
        old_pair_counts.append(old.n_successive_pairs)
        new_pair_counts.append(new.n_successive_pairs)
        if np.isfinite(old.rmssd_ms) and np.isfinite(new.rmssd_ms):
            rmssd_deltas.append(new.rmssd_ms - old.rmssd_ms)
        if np.isfinite(old.pnn50_fraction) and np.isfinite(new.pnn50_fraction):
            pnn50_deltas.append(new.pnn50_fraction - old.pnn50_fraction)

    return {
        "source": path.as_posix(),
        "window_seconds": window_seconds,
        "rows": int(len(intervals)),
        "records": int(intervals["record_id"].nunique()),
        "windows": len(false_pairs),
        "windows_with_false_successive_pairs_old": int(
            np.count_nonzero(np.asarray(false_pairs) > 0)
        ),
        "false_successive_pairs_old_total": int(np.sum(false_pairs)),
        "false_successive_pairs_old_max_per_window": int(np.max(false_pairs)),
        "old_successive_pairs_total": int(np.sum(old_pair_counts)),
        "new_successive_pairs_total": int(np.sum(new_pair_counts)),
        "boundary_assignment_changes": int(np.count_nonzero(old_window != new_window)),
        "rmssd_delta_new_minus_old_ms": _delta_summary(rmssd_deltas),
        "pnn50_fraction_delta_new_minus_old": _delta_summary(pnn50_deltas),
    }


def _delta_summary(values: list[float]) -> dict[str, float]:
    array = np.asarray(values, dtype=np.float64)
    if array.size == 0 or not np.isfinite(array).all():
        raise ValueError("Topology audit requires finite paired metric differences")
    return {
        "min": float(np.min(array)),
        "median": float(np.median(array)),
        "max": float(np.max(array)),
        "max_absolute": float(np.max(np.abs(array))),
    }


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Compare legacy compacted-NN metrics with topology-aware metrics."
    )
    parser.add_argument("intervals_csv", type=Path)
    parser.add_argument("--window-seconds", type=float, default=300.0)
    args = parser.parse_args()
    result = audit_topology(args.intervals_csv, window_seconds=args.window_seconds)
    print(json.dumps(result, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
