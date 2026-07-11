import math

import numpy as np
import pandas as pd

from physio_signal_lab.features.hrv_frequency import frequency_domain_hrv
from physio_signal_lab.features.rr_nn import (
    contiguous_nn_segments,
    frequency_window_metrics,
)


def _grid() -> np.ndarray:
    return np.linspace(1 / 300, 0.5, 2048)


def _intervals(count: int = 240) -> pd.DataFrame:
    index = np.arange(count, dtype=np.int64)
    end_time = index.astype(np.float64) + 1.0
    rr_ms = 1000.0 + 50.0 * np.sin(2.0 * np.pi * 0.10 * end_time)
    return pd.DataFrame(
        {
            "record_id": ["synthetic"] * count,
            "cohort": ["test"] * count,
            "age": [40] * count,
            "sex": ["X"] * count,
            "interval_index": index,
            "start_time_s": index.astype(np.float64),
            "end_time_s": end_time,
            "rr_ms": rr_ms,
            "is_nn": np.ones(count, dtype=bool),
            "correction_flag": ["none"] * count,
        }
    )


def _frequency_windows(
    intervals: pd.DataFrame,
    *,
    min_duration_s: float = 240.0,
    min_nn_intervals: int = 150,
    nperseg_seconds: float = 120.0,
) -> pd.DataFrame:
    return frequency_window_metrics(
        intervals,
        window_seconds=300.0,
        interpolation_hz=4.0,
        nperseg_seconds=nperseg_seconds,
        lf_band=(0.04, 0.15),
        hf_band=(0.15, 0.40),
        lomb_frequency_grid_hz=_grid(),
        min_nn_intervals=min_nn_intervals,
        min_selected_segment_duration_s=min_duration_s,
        max_bridge_gap_s=0.0,
        policy_version="test-2.0",
    )


def test_gap_and_correction_boundaries_split_contiguous_segments():
    intervals = _intervals(8)
    intervals.loc[3, "is_nn"] = False
    intervals.loc[6, "correction_flag"] = "synthetic_correction"
    segments = contiguous_nn_segments(intervals, max_bridge_gap_s=0.0)
    assert [segment["interval_index"].tolist() for segment in segments] == [
        [0, 1, 2],
        [4, 5],
        [6],
        [7],
    ]


def test_exact_duration_threshold_is_accepted_and_below_is_rejected():
    exact_frame = _frequency_windows(_intervals(240))
    required_qc = {
        "nominal_window_start_s",
        "nominal_window_end_s",
        "nominal_window_duration_s",
        "observed_start_s",
        "observed_end_s",
        "observed_duration_s",
        "total_intervals",
        "nn_intervals",
        "nn_coverage_fraction",
        "gap_count",
        "max_gap_s",
        "excluded_duration_proxy_s",
        "contiguous_segment_count",
        "longest_segment_duration_s",
        "selected_segment_start_s",
        "selected_segment_end_s",
        "selected_segment_duration_s",
        "frequency_valid",
        "frequency_invalid_reason",
        "frequency_policy_version",
    }
    assert required_qc <= set(exact_frame.columns)
    exact = exact_frame.iloc[0]
    below = _frequency_windows(_intervals(239)).iloc[0]
    assert exact["selected_segment_duration_s"] == 240.0
    assert bool(exact["frequency_valid"])
    assert below["selected_segment_duration_s"] == 239.0
    assert not bool(below["frequency_valid"])
    assert below["frequency_invalid_reason"] == "insufficient_segment_duration"


def test_internal_gap_is_never_bridged_and_reports_burden():
    intervals = _intervals(300)
    intervals.loc[150, "is_nn"] = False
    result = _frequency_windows(intervals).iloc[0]
    assert result["contiguous_segment_count"] == 2
    assert result["gap_count"] == 1
    assert result["max_gap_s"] == 1.0
    assert result["accepted_bridged_gap_count"] == 0
    assert result["selected_segment_duration_s"] == 150.0
    assert result["frequency_invalid_reason"] == "insufficient_segment_duration"


def test_longest_segment_selection_is_deterministic_after_row_permutation():
    intervals = _intervals(260)
    intervals.loc[120, "is_nn"] = False
    first = _frequency_windows(
        intervals, min_duration_s=100.0, min_nn_intervals=100
    ).iloc[0]
    shuffled = intervals.sample(frac=1.0, random_state=42)
    second = _frequency_windows(
        shuffled, min_duration_s=100.0, min_nn_intervals=100
    ).iloc[0]
    for column in [
        "selected_segment_start_s",
        "selected_segment_end_s",
        "welch_lf_power_ms2",
        "lomb_lf_power_norm",
    ]:
        assert math.isclose(first[column], second[column])


def test_duplicate_and_nonmonotonic_timestamps_fail_closed():
    duplicate = _intervals(240)
    duplicate.loc[1, "interval_index"] = 0
    duplicate_result = _frequency_windows(duplicate).iloc[0]
    assert duplicate_result["frequency_invalid_reason"] == "duplicate_interval_index"

    nonmonotonic = _intervals(240)
    nonmonotonic.loc[1, ["start_time_s", "end_time_s"]] = [0.25, 0.5]
    nonmonotonic_result = _frequency_windows(nonmonotonic).iloc[0]
    assert nonmonotonic_result["frequency_invalid_reason"] == (
        "non_monotonic_timestamps"
    )


def test_insufficient_frequency_resolution_is_rejected():
    result = _frequency_windows(_intervals(240), nperseg_seconds=1.0).iloc[0]
    assert not bool(result["frequency_valid"])
    assert result["frequency_invalid_reason"] == "insufficient_frequency_resolution"


def test_constant_tachogram_reports_nonfinite_power_reason():
    intervals = _intervals(240)
    intervals["rr_ms"] = 1000.0
    result = _frequency_windows(intervals).iloc[0]
    assert not bool(result["frequency_valid"])
    assert result["frequency_invalid_reason"] == "nonfinite_band_power"


def test_frequency_is_time_translation_invariant_and_powers_are_nonnegative():
    time_s = np.arange(1.0, 241.0)
    rr_ms = 1000.0 + 50.0 * np.sin(2.0 * np.pi * 0.10 * time_s)
    kwargs = {
        "interpolation_hz": 4.0,
        "nperseg_seconds": 120.0,
        "lf_band": (0.04, 0.15),
        "hf_band": (0.15, 0.40),
        "lomb_frequency_grid_hz": _grid(),
        "min_nn_intervals": 150,
    }
    first = frequency_domain_hrv(time_s, rr_ms, **kwargs)
    shifted = frequency_domain_hrv(time_s + 10_000.0, rr_ms, **kwargs)
    for name in [
        "welch_lf_power_ms2",
        "welch_hf_power_ms2",
        "lomb_lf_power_norm",
        "lomb_hf_power_norm",
    ]:
        value = getattr(first, name)
        assert value >= 0
        assert math.isclose(value, getattr(shifted, name), rel_tol=1e-10, abs_tol=1e-12)
