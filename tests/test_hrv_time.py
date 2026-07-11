import math

import numpy as np
import pandas as pd
import pytest

from physio_signal_lab.features.hrv_time import (
    flagged_interpolate,
    time_domain_hrv,
    time_domain_hrv_from_intervals,
)


def test_time_domain_hrv_known_sequence():
    intervals = np.array([1000.0, 1020.0, 980.0, 1000.0])
    metrics = time_domain_hrv(intervals)
    assert metrics.n_intervals == 4
    assert metrics.n_successive_pairs == 3
    assert math.isclose(metrics.mean_nn_ms, 1000.0)
    assert math.isclose(metrics.sdnn_ms, 16.32993161855452)
    assert math.isclose(metrics.rmssd_ms, math.sqrt((20**2 + 40**2 + 20**2) / 3))
    assert math.isclose(metrics.pnn50_fraction, 0.0)


def test_time_domain_hrv_does_not_bridge_invalid_interval():
    metrics = time_domain_hrv(
        np.array([1000.0, 500.0, 1100.0]),
        valid_mask=np.array([True, False, True]),
    )
    assert metrics.n_intervals == 2
    assert metrics.n_successive_pairs == 0
    assert math.isnan(metrics.rmssd_ms)
    assert math.isnan(metrics.pnn50_fraction)


def test_time_domain_hrv_respects_interval_index_gaps():
    metrics = time_domain_hrv(
        np.array([1000.0, 1100.0, 900.0]),
        interval_index=np.array([0, 2, 3]),
    )
    assert metrics.n_successive_pairs == 1
    assert math.isclose(metrics.rmssd_ms, 200.0)
    assert math.isclose(metrics.pnn50_fraction, 1.0)


def test_time_domain_hrv_from_intervals_sorts_without_bridging():
    intervals = pd.DataFrame(
        {
            "interval_index": [2, 0, 1],
            "rr_ms": [900.0, 1000.0, 500.0],
            "is_nn": [True, True, False],
        }
    )
    metrics = time_domain_hrv_from_intervals(intervals)
    assert metrics.n_intervals == 2
    assert metrics.n_successive_pairs == 0


def test_time_domain_hrv_rejects_duplicate_indices_and_nonpositive_nn():
    duplicate = pd.DataFrame(
        {
            "interval_index": [0, 0],
            "rr_ms": [1000.0, 1010.0],
            "is_nn": [True, True],
        }
    )
    with pytest.raises(ValueError, match="unique"):
        time_domain_hrv_from_intervals(duplicate)
    with pytest.raises(ValueError, match="positive"):
        time_domain_hrv(np.array([1000.0, 0.0]))


def test_time_domain_hrv_all_invalid_has_no_pairs():
    metrics = time_domain_hrv(
        np.array([1000.0, 1100.0]),
        valid_mask=np.array([False, False]),
    )
    assert metrics.n_intervals == 0
    assert metrics.n_successive_pairs == 0
    assert math.isnan(metrics.mean_nn_ms)


def test_flagged_interpolate_replaces_only_flagged_values():
    intervals = np.array([1000.0, 500.0, 1100.0, 900.0])
    repaired = flagged_interpolate(intervals, np.array([False, True, False, False]))
    assert repaired.tolist() == [1000.0, 1050.0, 1100.0, 900.0]


def test_flagged_interpolate_all_invalid_returns_empty():
    intervals = np.array([500.0, 500.0])
    repaired = flagged_interpolate(intervals, np.array([True, True]))
    assert repaired.size == 0


def test_flagged_interpolate_treats_nan_as_invalid_in_original_index_space():
    intervals = np.array([1000.0, np.nan, 1020.0])
    repaired = flagged_interpolate(intervals, np.array([False, True, False]))
    assert repaired.tolist() == [1000.0, 1010.0, 1020.0]
