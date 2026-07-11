from __future__ import annotations

from dataclasses import dataclass
from hashlib import blake2b

import numpy as np
import pandas as pd

from physio_signal_lab.features.hrv_time import (
    hrv_to_dict,
    time_domain_hrv,
)


METRIC_NAMES = ("mean_nn_ms", "sdnn_ms", "rmssd_ms", "pnn50_fraction")


@dataclass(frozen=True)
class CorruptedIntervals:
    intervals_ms: np.ndarray
    invalid_mask: np.ndarray
    injected_events: int
    beat_times_ms: np.ndarray
    reference_beat_times_ms: np.ndarray
    reference_span_ms: float


@dataclass(frozen=True)
class CorrectionResult:
    intervals_ms: np.ndarray
    valid_mask: np.ndarray
    interval_index: np.ndarray
    beat_times_ms: np.ndarray
    strategy: str
    topology_restored: bool

    @property
    def usable_fraction(self) -> float:
        if self.valid_mask.size == 0:
            return float("nan")
        return float(np.mean(self.valid_mask))


def _intervals_to_beats(intervals_ms: np.ndarray) -> np.ndarray:
    intervals = np.asarray(intervals_ms, dtype=np.float64)
    if intervals.ndim != 1:
        raise ValueError("intervals_ms must be one-dimensional")
    if np.any(intervals <= 0) or not np.isfinite(intervals).all():
        raise ValueError("intervals_ms must be finite and positive")
    return np.concatenate([[0.0], np.cumsum(intervals)])


def _from_beats(
    beat_times_ms: np.ndarray,
    invalid_mask: np.ndarray,
    *,
    injected_events: int,
    reference_beat_times_ms: np.ndarray,
) -> CorruptedIntervals:
    beats = np.asarray(beat_times_ms, dtype=np.float64)
    if beats.ndim != 1 or beats.size < 2:
        raise ValueError("beat_times_ms must contain at least two timestamps")
    if not np.isfinite(beats).all():
        raise ValueError("beat_times_ms must be finite")
    if np.any(np.diff(beats) <= 0):
        raise ValueError("beat_times_ms must be strictly increasing")
    intervals = np.diff(beats)
    mask = np.asarray(invalid_mask, dtype=bool)
    if intervals.shape != mask.shape:
        raise ValueError("invalid_mask must match interval count")
    reference_beats = np.asarray(reference_beat_times_ms, dtype=np.float64)
    if reference_beats.ndim != 1 or reference_beats.size < 2:
        raise ValueError("reference_beat_times_ms must contain at least two timestamps")
    if not np.isfinite(reference_beats).all() or np.any(np.diff(reference_beats) <= 0):
        raise ValueError(
            "reference_beat_times_ms must be finite and strictly increasing"
        )
    return CorruptedIntervals(
        intervals_ms=intervals,
        invalid_mask=mask,
        injected_events=injected_events,
        beat_times_ms=beats,
        reference_beat_times_ms=reference_beats,
        reference_span_ms=float(reference_beats[-1] - reference_beats[0]),
    )


def stable_seed(base_seed: int, *parts: object) -> int:
    h = blake2b(digest_size=8)
    h.update(str(base_seed).encode("utf-8"))
    for part in parts:
        h.update(b"|")
        h.update(str(part).encode("utf-8"))
    return int.from_bytes(h.digest(), byteorder="little", signed=False) % (2**32)


def _event_count(n_intervals: int, rate: float) -> int:
    if n_intervals <= 0:
        return 0
    if rate <= 0:
        return 0
    return max(1, int(round(n_intervals * rate)))


def _non_overlapping_starts(
    rng: np.random.Generator,
    *,
    max_start: int,
    count: int,
) -> list[int]:
    candidates = rng.permutation(np.arange(max_start + 1, dtype=np.int64))
    selected: list[int] = []
    blocked: set[int] = set()
    for candidate in candidates:
        c = int(candidate)
        if c in blocked:
            continue
        selected.append(c)
        blocked.update({c - 1, c, c + 1})
        if len(selected) >= count:
            break
    return sorted(selected)


def inject_missed_beat(
    intervals_ms: np.ndarray,
    *,
    rate: float,
    rng: np.random.Generator,
) -> CorruptedIntervals:
    reference_beats = _intervals_to_beats(intervals_ms)
    intervals = np.diff(reference_beats)
    count = min(_event_count(intervals.size, rate), max(0, intervals.size - 1))
    selected_boundaries = set(
        int(index)
        for index in rng.choice(np.arange(1, intervals.size), size=count, replace=False)
    )
    kept_original_indices = [
        index
        for index in range(reference_beats.size)
        if index not in selected_boundaries
    ]
    corrupted_beats = reference_beats[kept_original_indices]
    invalid = []
    for left, right in zip(kept_original_indices, kept_original_indices[1:]):
        invalid.append(any(left < boundary < right for boundary in selected_boundaries))
    return _from_beats(
        corrupted_beats,
        np.asarray(invalid, dtype=bool),
        injected_events=len(selected_boundaries),
        reference_beat_times_ms=reference_beats,
    )


def inject_spurious_extra_beat(
    intervals_ms: np.ndarray,
    *,
    rate: float,
    rng: np.random.Generator,
) -> CorruptedIntervals:
    reference_beats = _intervals_to_beats(intervals_ms)
    intervals = np.diff(reference_beats)
    count = min(_event_count(intervals.size, rate), intervals.size)
    selected = set(rng.choice(intervals.size, size=count, replace=False).tolist())
    beat_entries: list[tuple[float, bool]] = [(float(reference_beats[0]), False)]
    for i, interval in enumerate(intervals):
        left = float(reference_beats[i])
        right = float(reference_beats[i + 1])
        if i in selected:
            beat_entries.append((left + float(interval) / 2.0, True))
        beat_entries.append((right, False))
    invalid = [
        beat_entries[i][1] or beat_entries[i + 1][1]
        for i in range(len(beat_entries) - 1)
    ]
    return _from_beats(
        np.asarray([value for value, _ in beat_entries], dtype=np.float64),
        np.asarray(invalid, dtype=bool),
        injected_events=len(selected),
        reference_beat_times_ms=reference_beats,
    )


def inject_timestamp_jitter(
    intervals_ms: np.ndarray,
    *,
    rate: float,
    jitter_ms: float,
    rng: np.random.Generator,
) -> CorruptedIntervals:
    reference_beats = _intervals_to_beats(intervals_ms)
    intervals = np.diff(reference_beats)
    if intervals.size < 2:
        return _from_beats(
            reference_beats,
            np.zeros(intervals.size, dtype=bool),
            injected_events=0,
            reference_beat_times_ms=reference_beats,
        )
    count = min(_event_count(intervals.size, rate), intervals.size - 1)
    boundaries = rng.choice(np.arange(1, intervals.size), size=count, replace=False)
    corrupted_beats = reference_beats.copy()
    invalid = np.zeros(intervals.size, dtype=bool)
    for boundary in boundaries:
        delta = float(rng.uniform(-jitter_ms, jitter_ms))
        left = boundary - 1
        right = boundary
        limit = 0.45 * min(intervals[left], intervals[right])
        delta = float(np.clip(delta, -limit, limit))
        corrupted_beats[boundary] += delta
        invalid[[left, right]] = True
    return _from_beats(
        corrupted_beats,
        invalid,
        injected_events=int(boundaries.size),
        reference_beat_times_ms=reference_beats,
    )


def inject_ectopic_short_long(
    intervals_ms: np.ndarray,
    *,
    rate: float,
    shift_fraction: float,
    rng: np.random.Generator,
) -> CorruptedIntervals:
    reference_beats = _intervals_to_beats(intervals_ms)
    intervals = np.diff(reference_beats)
    if intervals.size < 2:
        return _from_beats(
            reference_beats,
            np.zeros(intervals.size, dtype=bool),
            injected_events=0,
            reference_beat_times_ms=reference_beats,
        )
    count = min(_event_count(intervals.size, rate), intervals.size - 1)
    boundaries = rng.choice(np.arange(1, intervals.size), size=count, replace=False)
    corrupted_beats = reference_beats.copy()
    invalid = np.zeros(intervals.size, dtype=bool)
    for boundary in boundaries:
        left = boundary - 1
        right = boundary
        shift = shift_fraction * min(intervals[left], intervals[right])
        corrupted_beats[boundary] -= shift
        invalid[[left, right]] = True
    return _from_beats(
        corrupted_beats,
        invalid,
        injected_events=int(boundaries.size),
        reference_beat_times_ms=reference_beats,
    )


def inject_artifact(
    intervals_ms: np.ndarray,
    *,
    artifact_type: str,
    rate: float,
    jitter_ms: float,
    ectopic_shift_fraction: float,
    rng: np.random.Generator,
) -> CorruptedIntervals:
    if artifact_type == "missed_beat":
        return inject_missed_beat(intervals_ms, rate=rate, rng=rng)
    if artifact_type == "spurious_extra_beat":
        return inject_spurious_extra_beat(intervals_ms, rate=rate, rng=rng)
    if artifact_type == "timestamp_jitter":
        return inject_timestamp_jitter(
            intervals_ms,
            rate=rate,
            jitter_ms=jitter_ms,
            rng=rng,
        )
    if artifact_type == "ectopic_short_long":
        return inject_ectopic_short_long(
            intervals_ms,
            rate=rate,
            shift_fraction=ectopic_shift_fraction,
            rng=rng,
        )
    raise ValueError(f"Unsupported artifact_type: {artifact_type}")


def apply_strategy(corrupted: CorruptedIntervals, *, strategy: str) -> CorrectionResult:
    if strategy == "no_correction":
        return CorrectionResult(
            intervals_ms=corrupted.intervals_ms.copy(),
            valid_mask=np.ones(corrupted.intervals_ms.size, dtype=bool),
            interval_index=np.arange(corrupted.intervals_ms.size, dtype=np.int64),
            beat_times_ms=corrupted.beat_times_ms.copy(),
            strategy=strategy,
            topology_restored=False,
        )
    if strategy == "conservative_censoring":
        return CorrectionResult(
            intervals_ms=corrupted.intervals_ms.copy(),
            valid_mask=~corrupted.invalid_mask.copy(),
            interval_index=np.arange(corrupted.intervals_ms.size, dtype=np.int64),
            beat_times_ms=corrupted.beat_times_ms.copy(),
            strategy=strategy,
            topology_restored=False,
        )
    if strategy == "oracle_topology_repair":
        intervals = np.diff(corrupted.reference_beat_times_ms)
        return CorrectionResult(
            intervals_ms=intervals,
            valid_mask=np.ones(intervals.size, dtype=bool),
            interval_index=np.arange(intervals.size, dtype=np.int64),
            beat_times_ms=corrupted.reference_beat_times_ms.copy(),
            strategy=strategy,
            topology_restored=True,
        )
    raise ValueError(f"Unsupported strategy: {strategy}")


def _longest_contiguous_nn_run(group: pd.DataFrame) -> pd.DataFrame:
    required = {"interval_index", "rr_ms", "is_nn"}
    missing = sorted(required - set(group.columns))
    if missing:
        raise ValueError(f"Missing interval columns: {missing}")
    nn = group[group["is_nn"]].sort_values("interval_index", kind="stable").copy()
    if nn.empty:
        raise ValueError("Artifact experiment requires at least one NN interval")
    indices = nn["interval_index"].to_numpy(dtype=np.int64)
    run_id = np.concatenate([[0], np.cumsum(np.diff(indices) != 1)])
    nn["_run_id"] = run_id
    run_sizes = nn.groupby("_run_id", sort=True).size()
    longest_id = int(run_sizes.idxmax())
    return nn[nn["_run_id"] == longest_id].drop(columns="_run_id")


def _error_columns(
    reference: dict[str, float | int],
    observed: dict[str, float | int],
) -> dict[str, float]:
    out: dict[str, float] = {}
    for metric in METRIC_NAMES:
        ref = float(reference[f"ref_{metric}"])
        obs = float(observed[f"test_{metric}"])
        abs_error = obs - ref
        out[f"abs_error_{metric}"] = abs_error
        out[f"rel_error_{metric}"] = (
            abs_error / ref if np.isfinite(ref) and abs(ref) > 0 else np.nan
        )
    return out


def artifact_experiment(
    intervals: pd.DataFrame,
    *,
    artifact_types: list[str],
    rates: list[float],
    repeats: int,
    strategies: list[str],
    seed: int,
    jitter_ms: float,
    ectopic_shift_fraction: float,
) -> pd.DataFrame:
    rows = []
    for record_id, group in intervals.groupby("record_id", sort=True):
        reference_run = _longest_contiguous_nn_run(group)
        nn = reference_run["rr_ms"].to_numpy(dtype=np.float64)
        reference_metrics = hrv_to_dict(time_domain_hrv(nn), prefix="ref_")
        meta = group.iloc[0]
        for artifact_type in artifact_types:
            for rate in rates:
                for repeat in range(repeats):
                    scenario_seed = stable_seed(
                        seed, record_id, artifact_type, rate, repeat
                    )
                    rng = np.random.default_rng(scenario_seed)
                    corrupted = inject_artifact(
                        nn,
                        artifact_type=artifact_type,
                        rate=float(rate),
                        jitter_ms=jitter_ms,
                        ectopic_shift_fraction=ectopic_shift_fraction,
                        rng=rng,
                    )
                    for strategy in strategies:
                        corrected = apply_strategy(corrupted, strategy=strategy)
                        observed_metrics = hrv_to_dict(
                            time_domain_hrv(
                                corrected.intervals_ms,
                                valid_mask=corrected.valid_mask,
                                interval_index=corrected.interval_index,
                            ),
                            prefix="test_",
                        )
                        row = {
                            "record_id": record_id,
                            "cohort": meta["cohort"],
                            "age": int(meta["age"]),
                            "sex": meta["sex"],
                            "artifact_type": artifact_type,
                            "artifact_rate": float(rate),
                            "repeat": repeat,
                            "strategy": strategy,
                            "seed": scenario_seed,
                            "injected_events": corrupted.injected_events,
                            "flagged_intervals": int(corrupted.invalid_mask.sum()),
                            "reference_intervals": int(nn.size),
                            "observed_intervals": int(corrupted.intervals_ms.size),
                            "corrected_intervals": int(corrected.intervals_ms.size),
                            "reference_beats": int(nn.size + 1),
                            "observed_beats": int(corrupted.beat_times_ms.size),
                            "corrected_beats": int(corrected.beat_times_ms.size),
                            "usable_fraction": corrected.usable_fraction,
                            "topology_restored": corrected.topology_restored,
                            "reference_run_start_index": int(
                                reference_run["interval_index"].iloc[0]
                            ),
                        }
                        row.update(reference_metrics)
                        row.update(observed_metrics)
                        row.update(_error_columns(reference_metrics, observed_metrics))
                        rows.append(row)
    return pd.DataFrame(rows)


def summarize_artifact_experiment(results: pd.DataFrame) -> pd.DataFrame:
    error_columns = [
        column for column in results.columns if column.startswith("rel_error_")
    ]
    grouped = results.groupby(
        ["artifact_type", "artifact_rate", "strategy"],
        sort=True,
    )
    summary = grouped[error_columns].agg(["median", "mean", "std"]).reset_index()
    summary.columns = [
        "_".join(part for part in column if part)
        if isinstance(column, tuple)
        else column
        for column in summary.columns
    ]
    return summary
