import math

import numpy as np
import pandas as pd

from physio_signal_lab.features.rr_nn import (
    right_closed_window_index,
    window_metrics,
)


def _intervals() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "record_id": ["synthetic"] * 4,
            "cohort": ["test"] * 4,
            "age": [40] * 4,
            "sex": ["X"] * 4,
            "interval_index": [0, 1, 2, 3],
            "end_time_s": [299.0, 300.0, 301.0, 302.0],
            "rr_ms": [1000.0, 500.0, 1100.0, 1000.0],
            "is_nn": [True, False, True, True],
        }
    )


def test_right_closed_windows_keep_exact_boundary_in_preceding_window():
    result = right_closed_window_index(
        np.array([0.0, 0.1, 300.0, 300.1, 600.0]),
        window_seconds=300.0,
    )
    assert result.tolist() == [0, 0, 0, 1, 1]


def test_window_metrics_do_not_compact_nn_across_exclusion():
    metrics = window_metrics(_intervals(), window_seconds=300.0)
    first = metrics[metrics["window_index"] == 0].iloc[0]
    second = metrics[metrics["window_index"] == 1].iloc[0]

    assert first["total_intervals"] == 2
    assert first["nn_intervals"] == 1
    assert first["n_successive_pairs"] == 0
    assert math.isnan(first["rmssd_ms"])

    assert second["total_intervals"] == 2
    assert second["nn_intervals"] == 2
    assert second["n_successive_pairs"] == 1
    assert math.isclose(second["rmssd_ms"], 100.0)
