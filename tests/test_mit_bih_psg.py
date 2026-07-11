import math
import sys
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from physio_signal_lab.io.mit_bih_psg import (
    build_mit_bih_psg_manifest,
    update_mit_bih_psg_manifest_checksums,
    validate_mit_bih_psg_manifest,
)
from physio_signal_lab.manifest import MANIFEST_COLUMNS
from physio_signal_lab.mit_bih_psg import (
    _count_threshold_segments,
    _count_desaturation_events,
    _count_desaturation_events_v2,
    _pre_event_rolling_baseline,
    _sleep_sample_mask,
    build_dataset_decision_report,
    channel_qc_window,
    dataset_readiness,
    exploratory_indicators,
    oxygen_artifact_review,
    parse_aux_note,
    read_annotation_epochs,
    respiratory_metrics,
    scale_spo2,
    spo2_artifact_masks,
    source_ahi_alignment,
    summarize_channel_quality,
)


STAGE_MAPPING = {
    "W": "WAKE",
    "1": "N1",
    "2": "N2",
    "3": "N3",
    "4": "N3",
    "R": "REM",
}


def test_read_annotation_epochs_separates_sequence_and_absolute_coordinates(
    monkeypatch,
):
    fake_wfdb = SimpleNamespace(
        rdheader=lambda _: SimpleNamespace(fs=1.0),
        rdann=lambda *_: SimpleNamespace(sample=[780], aux_note=["2 H"]),
    )
    monkeypatch.setitem(sys.modules, "wfdb", fake_wfdb)

    epochs = read_annotation_epochs(
        record_id="slp16",
        raw_dir="unused",
        epoch_seconds=30.0,
        stage_mapping=STAGE_MAPPING,
        excluded_stage_tokens={"MT"},
        grid_tolerance_seconds=0.001,
    )

    row = epochs.iloc[0]
    assert row["annotation_sequence_index"] == 0
    assert row["absolute_epoch_index"] == 26
    assert row["onset_sample"] == 780
    assert row["grid_alignment_error_seconds"] == pytest.approx(0.0)
    assert "epoch_index" not in epochs


def test_read_annotation_epochs_rejects_off_grid_annotation(monkeypatch):
    fake_wfdb = SimpleNamespace(
        rdheader=lambda _: SimpleNamespace(fs=1.0),
        rdann=lambda *_: SimpleNamespace(sample=[781], aux_note=["2"]),
    )
    monkeypatch.setitem(sys.modules, "wfdb", fake_wfdb)

    with pytest.raises(ValueError, match="Off-grid MIT-BIH annotation"):
        read_annotation_epochs(
            record_id="slp16",
            raw_dir="unused",
            epoch_seconds=30.0,
            stage_mapping=STAGE_MAPPING,
            excluded_stage_tokens={"MT"},
            grid_tolerance_seconds=0.001,
        )


def test_whole_record_qc_detects_late_dropout_and_clipping():
    fs = 10.0
    clean = np.sin(np.linspace(0.0, 30.0, 600, endpoint=False))
    late_dropout = np.zeros(600)
    clipped = clean.copy()
    clipped[-100:] = float(clipped.max())
    rows = []
    for window_index, signal in enumerate([clean, late_dropout, clipped]):
        metrics = channel_qc_window(
            signal,
            fs=fs,
            flatline_tolerance=1e-9,
            flatline_min_seconds=5.0,
            clipping_min_seconds=5.0,
        )
        rows.append(
            {
                "record_id": "fixture",
                "channel_index": 0,
                "channel_name": "Resp",
                "unit": "l",
                "sampling_rate_hz": fs,
                "record_duration_hours": 0.05,
                "is_respiration_channel": True,
                "is_spo2_channel": False,
                "window_index": window_index,
                "window_start_seconds": window_index * 60.0,
                "window_duration_seconds": 60.0,
                **metrics,
            }
        )
    windows = pd.DataFrame(rows)
    summary = summarize_channel_quality(
        windows,
        max_missing_fraction=0.01,
        max_flatline_fraction=0.05,
        max_clipped_fraction=0.01,
        min_valid_fraction=0.95,
        max_longest_dropout_seconds=60.0,
    ).iloc[0]

    assert windows.iloc[0]["valid_fraction"] > 0.99
    assert windows.iloc[1]["flatline_fraction"] > 0.99
    assert windows.iloc[2]["clipped_fraction"] > 0.15
    assert summary["window_count"] == 3
    assert summary["longest_dropout_seconds"] >= 60.0
    assert summary["qc_status"] == "review_required"


def test_whole_record_qc_rejects_local_long_dropout_despite_low_global_fraction():
    rows = []
    for window_index in range(100):
        bad = window_index in {50, 51}
        rows.append(
            {
                "record_id": "late_dropout",
                "channel_index": 0,
                "channel_name": "Resp",
                "unit": "l",
                "sampling_rate_hz": 1.0,
                "record_duration_hours": 100 / 60,
                "is_respiration_channel": True,
                "is_spo2_channel": False,
                "window_index": window_index,
                "window_start_seconds": window_index * 60.0,
                "window_duration_seconds": 60.0,
                "sample_count": 60,
                "valid_fraction": 0.0 if bad else 1.0,
                "missing_fraction": 1.0 if bad else 0.0,
                "flatline_fraction": 0.0,
                "clipped_fraction": 0.0,
                "longest_dropout_seconds": 60.0 if bad else 0.0,
                "dynamic_range_p05": 0.0,
                "dynamic_range_p50": 1.0,
                "dynamic_range_p95": 2.0,
            }
        )
    summary = summarize_channel_quality(
        pd.DataFrame(rows),
        max_missing_fraction=0.05,
        max_flatline_fraction=0.05,
        max_clipped_fraction=0.05,
        min_valid_fraction=0.95,
        max_longest_dropout_seconds=60.0,
    ).iloc[0]

    assert summary["missing_fraction"] == pytest.approx(0.02)
    assert summary["longest_dropout_seconds"] == pytest.approx(120.0)
    assert summary["qc_status"] == "review_required"
    assert summary["qc_reason"] == "longest_dropout_seconds"


def test_mit_bih_checksum_update_ignores_skipped_existing_files(tmp_path):
    local = tmp_path / "slp01a.hea"
    local.write_text("corrupted", encoding="utf-8")
    manifest = tmp_path / "manifest.csv"
    manifest.write_text(
        "\n".join(
            [
                ",".join(MANIFEST_COLUMNS),
                f"2.0,MIT-BIH PSG,1.0.0,doi,license,2026-06-23,file://source,slp01a,{local.as_posix()},,,,true,",
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    summary = pd.DataFrame(
        [
            {
                "record_id": "slp01a",
                "file_extension": "hea",
                "local_path": local.as_posix(),
                "status": "skipped_existing",
                "local_observed_sha256": "observed",
            }
        ]
    )

    update_mit_bih_psg_manifest_checksums(manifest, download_results=summary)
    validation = validate_mit_bih_psg_manifest(manifest)

    assert validation["checksum_ok"].tolist() == [False]
    migrated = pd.read_csv(manifest)
    assert pd.isna(migrated.iloc[0]["observed_sha256"])


def test_parse_aux_note_maps_stage_and_event_tokens():
    parsed = parse_aux_note(
        "4 LA LA",
        stage_mapping=STAGE_MAPPING,
        excluded_stage_tokens={"MT"},
    )

    assert parsed.sleep_stage_raw == "4"
    assert parsed.mapped_stage == "N3"
    assert parsed.included
    assert parsed.included_sleep
    assert parsed.event_tokens == ("LA", "LA")


def test_parse_aux_note_excludes_movement_time_with_respiratory_event():
    parsed = parse_aux_note(
        "MT X",
        stage_mapping=STAGE_MAPPING,
        excluded_stage_tokens={"MT"},
    )

    assert parsed.sleep_stage_raw == "MT"
    assert parsed.mapped_stage == ""
    assert not parsed.included
    assert not parsed.included_sleep
    assert parsed.event_tokens == ("X",)


def test_respiratory_metrics_count_sleep_events_per_sleep_hour():
    epochs = pd.DataFrame(
        [
            {
                "record_id": "slp01a",
                "mapped_stage": "WAKE",
                "included": True,
                "included_sleep": False,
                "respiratory_event_count": 1,
                "respiratory_event_epoch": True,
                "hypopnea_count": 1,
                "obstructive_apnea_count": 0,
                "central_apnea_count": 0,
                "arousal_associated_respiratory_count": 0,
            },
            {
                "record_id": "slp01a",
                "mapped_stage": "N2",
                "included": True,
                "included_sleep": True,
                "respiratory_event_count": 1,
                "respiratory_event_epoch": True,
                "hypopnea_count": 0,
                "obstructive_apnea_count": 1,
                "central_apnea_count": 0,
                "arousal_associated_respiratory_count": 0,
            },
            {
                "record_id": "slp01a",
                "mapped_stage": "REM",
                "included": True,
                "included_sleep": True,
                "respiratory_event_count": 1,
                "respiratory_event_epoch": True,
                "hypopnea_count": 1,
                "obstructive_apnea_count": 0,
                "central_apnea_count": 0,
                "arousal_associated_respiratory_count": 1,
            },
        ]
    )

    metrics = respiratory_metrics(
        epochs,
        source_reported_ahi={"slp01a": 17.0},
        epoch_seconds=30.0,
    )
    row = metrics.iloc[0]

    assert row["sleep_minutes"] == pytest.approx(1.0)
    assert row["sleep_respiratory_event_count"] == 2
    assert row["all_epoch_respiratory_event_count"] == 3
    assert row["annotation_event_burden_per_hour_proxy"] == pytest.approx(120.0)
    assert row["obstructive_apnea_annotation_tokens_per_sleep_hour_proxy"] == (
        pytest.approx(60.0)
    )
    assert row["hypopnea_annotation_tokens_per_sleep_hour_proxy"] == pytest.approx(60.0)
    assert row["proxy_burden_bin"] == "high_proxy_burden"
    assert "no_event_duration_or_merge" in row["proxy_limitations"]
    assert row["source_ahi_alignment_status"] == "needs_manual_review"


def test_respiratory_metrics_return_nan_when_no_sleep_epochs():
    epochs = pd.DataFrame(
        [
            {
                "record_id": "slp00",
                "mapped_stage": "WAKE",
                "included": True,
                "included_sleep": False,
                "respiratory_event_count": 0,
                "respiratory_event_epoch": False,
                "hypopnea_count": 0,
                "obstructive_apnea_count": 0,
                "central_apnea_count": 0,
                "arousal_associated_respiratory_count": 0,
            }
        ]
    )

    metrics = respiratory_metrics(epochs, source_reported_ahi={}, epoch_seconds=30.0)

    assert math.isnan(float(metrics.iloc[0]["annotation_event_burden_per_hour_proxy"]))
    assert metrics.iloc[0]["proxy_burden_bin"] == "unavailable"


def test_source_ahi_alignment_separates_estimated_source_records():
    metrics = pd.DataFrame(
        [
            {
                "record_id": "slp67x",
                "annotation_event_burden_per_hour_proxy": 79.0,
                "source_reported_ahi": 0.7,
                "annotation_proxy_minus_source_reported_ahi": 78.3,
                "source_ahi_alignment_status": "needs_manual_review",
                "source_ahi_note": "",
                "sleep_respiratory_event_count": 54,
                "sleep_hours": 0.6833333333333333,
                "hypopnea_annotation_tokens_per_sleep_hour_proxy": 60.0,
                "obstructive_apnea_annotation_tokens_per_sleep_hour_proxy": 19.0,
                "central_apnea_annotation_tokens_per_sleep_hour_proxy": 0.0,
            },
            {
                "record_id": "slp41",
                "annotation_event_burden_per_hour_proxy": 0.0,
                "source_reported_ahi": 60.0,
                "annotation_proxy_minus_source_reported_ahi": -60.0,
                "source_ahi_alignment_status": "source_ahi_estimated_annotation_unavailable",
                "source_ahi_note": "estimated_from_visual_review_apnea_annotations_unavailable",
                "sleep_respiratory_event_count": 0,
                "sleep_hours": 2.0,
                "hypopnea_annotation_tokens_per_sleep_hour_proxy": 0.0,
                "obstructive_apnea_annotation_tokens_per_sleep_hour_proxy": 0.0,
                "central_apnea_annotation_tokens_per_sleep_hour_proxy": 0.0,
            },
        ]
    )

    alignment = source_ahi_alignment(metrics)
    by_record = alignment.set_index("record_id")

    assert by_record.loc["slp67x", "review_priority"] == "manual_review_high"
    assert by_record.loc["slp67x", "dominant_respiratory_event_type"] == "hypopnea"
    assert by_record.loc["slp41", "review_priority"] == "separate_source_review"
    assert (
        "do not interpret annotation burden" in by_record.loc["slp41", "review_focus"]
    )


def test_exploratory_indicators_use_only_proxy_scoped_semantics():
    metrics = pd.DataFrame(
        [
            {
                "record_id": "slp01a",
                "annotation_event_burden_per_hour_proxy": 17.0,
                "proxy_burden_bin": "mid_proxy_burden",
                "annotation_proxy_minus_source_reported_ahi": 2.0,
                "source_ahi_alignment_status": "roughly_aligned",
                "proxy_limitations": "annotation_token_count",
            }
        ]
    )
    quality = pd.DataFrame(
        [
            {
                "record_id": "slp01a",
                "is_respiration_channel": True,
                "is_spo2_channel": False,
                "has_dynamic_signal": True,
                "qc_status": "pass",
            }
        ]
    )

    indicators = exploratory_indicators(metrics, quality)

    statuses = set(indicators["status"])
    assert "available" in statuses
    assert "unavailable" in statuses
    assert not any("screen" in status for status in statuses)
    assert "annotation_event_burden_per_hour_proxy" in set(
        indicators["indicator_proxy"]
    )


def test_count_threshold_segments_enforces_minimum_duration():
    mask = [False, True, True, False, True, True, True, True, False]

    count, seconds = _count_threshold_segments(
        mask,
        fs=1.0,
        min_duration_seconds=3.0,
    )

    assert count == 1
    assert seconds == pytest.approx(4.0)


def test_sleep_sample_mask_keeps_wake_samples_out_and_clips_epochs():
    epochs = pd.DataFrame(
        [
            {
                "included_sleep": False,
                "onset_seconds": 0.0,
                "epoch_duration_seconds": 2.0,
            },
            {
                "included_sleep": True,
                "onset_seconds": 2.0,
                "epoch_duration_seconds": 3.0,
            },
            {
                "included_sleep": True,
                "onset_seconds": 6.0,
                "epoch_duration_seconds": 10.0,
            },
        ]
    )

    mask = _sleep_sample_mask(epochs, sample_count=10, fs=1.0)

    np.testing.assert_array_equal(
        mask,
        np.array([False, False, True, True, True, False, True, True, True, True]),
    )


def test_pre_event_desaturation_scorer_uses_local_baseline_and_sleep_scope():
    signal = np.array([96, 96, 96, 92, 92, 92, 96, 96], dtype=float)
    plausible = np.ones(signal.shape, dtype=bool)
    sleep_scope = np.array([False, False, True, True, True, True, True, True])

    baseline = _pre_event_rolling_baseline(
        signal,
        plausible,
        fs=1.0,
        baseline_window_seconds=3.0,
    )
    count, seconds = _count_desaturation_events(
        signal,
        baseline=baseline,
        plausible=plausible,
        scope=sleep_scope,
        fs=1.0,
        drop_pct=3.0,
        min_duration_seconds=2.0,
    )

    assert count == 1
    assert seconds == pytest.approx(3.0)


def test_spo2_scaling_requires_explicit_supported_units():
    percent, provenance, status = scale_spo2(np.array([95.0]), unit="%")
    fraction, fraction_provenance, fraction_status = scale_spo2(
        np.array([0.95]), unit="fraction"
    )
    ambiguous, ambiguous_provenance, ambiguous_status = scale_spo2(
        np.array([95.0]), unit=""
    )

    np.testing.assert_array_equal(percent, [95.0])
    np.testing.assert_array_equal(fraction, [95.0])
    np.testing.assert_array_equal(ambiguous, [95.0])
    assert provenance == "header_unit_percent_identity"
    assert fraction_provenance == "header_unit_fraction_times_100"
    assert status == fraction_status == "confirmed"
    assert ambiguous_provenance == "ambiguous_or_unsupported_header_unit"
    assert ambiguous_status == "review_required"


def test_spo2_artifact_masks_exclude_dropout_flatline_and_clipping():
    signal = np.r_[
        np.linspace(94.0, 97.0, 20),
        np.full(10, np.nan),
        np.full(10, 95.0),
        np.full(10, 100.0),
    ]
    masks = spo2_artifact_masks(
        signal,
        fs=1.0,
        plausible_min_pct=40.0,
        plausible_max_pct=100.0,
        flatline_tolerance_pct=0.01,
        flatline_min_seconds=5.0,
        clipping_min_seconds=5.0,
    )

    assert masks["dropout"][20:30].all()
    assert masks["flatline"][30:40].all()
    assert masks["clipping"][40:50].all()
    assert not masks["valid"][20:].any()


def test_v2_desaturation_rule_requires_recovery_and_merges_short_gap():
    signal = np.array([96, 96, 92, 92, 96, 92, 92, 96, 96], dtype=float)
    baseline = np.full(signal.shape, 96.0)
    valid = np.ones(signal.shape, dtype=bool)
    scope = np.ones(signal.shape, dtype=bool)

    count, seconds = _count_desaturation_events_v2(
        signal,
        baseline=baseline,
        valid=valid,
        scope=scope,
        fs=1.0,
        drop_pct=3.0,
        min_duration_seconds=3.0,
        recovery_pct=2.0,
        recovery_window_seconds=2.0,
        refractory_seconds=1.0,
        merge_gap_seconds=1.0,
    )
    no_recovery_count, _ = _count_desaturation_events_v2(
        np.array([96, 96, 92, 92, 92], dtype=float),
        baseline=np.full(5, 96.0),
        valid=np.ones(5, dtype=bool),
        scope=np.ones(5, dtype=bool),
        fs=1.0,
        drop_pct=3.0,
        min_duration_seconds=2.0,
        recovery_pct=2.0,
        recovery_window_seconds=2.0,
        refractory_seconds=1.0,
        merge_gap_seconds=1.0,
    )

    assert count == 1
    assert seconds == pytest.approx(5.0)
    assert no_recovery_count == 0


def test_exploratory_indicators_include_oxygen_proxy_when_available():
    metrics = pd.DataFrame(
        [
            {
                "record_id": "slp59",
                "annotation_event_burden_per_hour_proxy": 55.3,
                "proxy_burden_bin": "high_proxy_burden",
                "annotation_proxy_minus_source_reported_ahi": 0.0,
                "source_ahi_alignment_status": "roughly_aligned",
                "proxy_limitations": "annotation_token_count",
            }
        ]
    )
    quality = pd.DataFrame(
        [
            {
                "record_id": "slp59",
                "is_respiration_channel": True,
                "is_spo2_channel": True,
                "has_dynamic_signal": True,
                "qc_status": "pass",
            }
        ]
    )
    oxygen = pd.DataFrame(
        [
            {
                "record_id": "slp59",
                "oxygen_status": "available",
                "sleep_desaturation_3pct_events_per_valid_hour_v2_proxy": 12.5,
                "sleep_desaturation_4pct_events_per_valid_hour_v2_proxy": 7.5,
                "sleep_desaturation_3pct_events_per_sleep_hour_proxy": 12.5,
                "desaturation_3pct_events_per_sleep_hour_proxy": 99.9,
                "time_below_90pct_pct_sleep_proxy": 2.5,
                "time_below_90pct_pct_recording_proxy": 88.8,
            }
        ]
    )

    indicators = exploratory_indicators(metrics, quality, oxygen)
    oxygen_row = indicators[
        indicators["indicator_proxy"]
        == "sleep_desaturation_3pct_events_per_sleep_hour_proxy"
    ].iloc[0]

    assert oxygen_row["status"] == "available"
    assert oxygen_row["evidence"] == "3% desaturation proxy: 12.5."


def test_oxygen_artifact_review_flags_implausible_or_disagreeing_odi():
    oxygen = pd.DataFrame(
        [
            {
                "record_id": "slp66",
                "oxygen_status": "available",
                "sleep_valid_fraction_pct": 91.0,
                "min_spo2_pct_proxy": 48.0,
                "time_below_90pct_pct_sleep_proxy": 42.0,
                "sleep_desaturation_3pct_events_per_valid_hour_v2_proxy": 53.2,
                "sleep_desaturation_4pct_events_per_valid_hour_v2_proxy": 24.1,
                "sleep_desaturation_3pct_events_per_sleep_hour_proxy": 10.0,
            },
            {
                "record_id": "slp01a",
                "oxygen_status": "no_spo2_channel",
            },
        ]
    )

    review = oxygen_artifact_review(oxygen).set_index("record_id")

    assert review.loc["slp66", "oxygen_review_status"] == "artifact_review_recommended"
    assert review.loc["slp66", "review_priority"] == "high"
    assert "very_low_spo2_value" in review.loc["slp66", "review_flags"]
    assert review.loc["slp01a", "oxygen_review_status"] == "not_available"


def test_dataset_readiness_separates_ready_and_manual_review_records():
    metrics = pd.DataFrame(
        [
            {"record_id": "slp60", "proxy_burden_bin": "high_proxy_burden"},
            {"record_id": "slp66", "proxy_burden_bin": "high_proxy_burden"},
            {"record_id": "slp41", "proxy_burden_bin": "low_proxy_burden"},
        ]
    )
    source_alignment = pd.DataFrame(
        [
            {
                "record_id": "slp60",
                "alignment_status": "roughly_aligned",
                "review_priority": "low",
                "delta_proxy_vs_source_ahi": 2.0,
            },
            {
                "record_id": "slp66",
                "alignment_status": "needs_manual_review",
                "review_priority": "manual_review_high",
                "delta_proxy_vs_source_ahi": 34.0,
            },
            {
                "record_id": "slp41",
                "alignment_status": "source_ahi_estimated_annotation_unavailable",
                "review_priority": "separate_source_review",
                "delta_proxy_vs_source_ahi": math.nan,
            },
        ]
    )
    oxygen = pd.DataFrame(
        [
            {"record_id": "slp60", "oxygen_status": "available"},
            {"record_id": "slp66", "oxygen_status": "available"},
            {"record_id": "slp41", "oxygen_status": "no_spo2_channel"},
        ]
    )
    oxygen_review = pd.DataFrame(
        [
            {
                "record_id": "slp60",
                "oxygen_review_status": "oxygen_review_ready",
                "review_priority": "low",
            },
            {
                "record_id": "slp66",
                "oxygen_review_status": "artifact_review_recommended",
                "review_priority": "medium",
            },
            {
                "record_id": "slp41",
                "oxygen_review_status": "not_available",
                "review_priority": "none",
            },
        ]
    )
    quality = pd.DataFrame(
        [
            {
                "record_id": record_id,
                "is_respiration_channel": True,
                "has_dynamic_signal": True,
            }
            for record_id in ["slp60", "slp66", "slp41"]
        ]
    )

    readiness = dataset_readiness(
        metrics=metrics,
        source_alignment=source_alignment,
        oxygen=oxygen,
        oxygen_review=oxygen_review,
        quality=quality,
    ).set_index("record_id")

    assert (
        readiness.loc["slp60", "exploratory_evidence_tier"]
        == "respiratory_plus_oxygen_learning_ready"
    )
    assert readiness.loc["slp60", "oxygen_learning_ready"]
    assert (
        readiness.loc["slp66", "exploratory_evidence_tier"]
        == "manual_source_alignment_needed"
    )
    assert (
        "source_ahi_alignment_needs_manual_review"
        in readiness.loc[
            "slp66",
            "main_limitations",
        ]
    )
    assert readiness.loc["slp41", "exploratory_evidence_tier"] == "source_context_only"

    decision = build_dataset_decision_report(
        records=["slp60", "slp66", "slp41"],
        readiness=readiness.reset_index(),
        source_alignment=source_alignment,
        oxygen_review=oxygen_review,
    )

    assert "Do not automatically add a richer PSG dataset" in decision
    assert "slp66" in decision


def test_build_mit_bih_psg_manifest_uses_physionet_record_files():
    config = {
        "dataset": {
            "name": "MIT-BIH Polysomnographic Database",
            "version": "1.0.0",
            "doi": "https://doi.org/10.13026/C23K5S",
            "license": "Open Data Commons Attribution License v1.0",
            "access_date": "2026-06-23",
            "source_base_url": "https://physionet.org/files/slpdb/1.0.0",
            "raw_dir": "data/raw/mit-bih-psg/1.0.0",
        },
        "selection": {
            "pilot_records": ["slp01a"],
            "files": ["hea", "dat", "st", "ecg"],
        },
    }

    manifest = build_mit_bih_psg_manifest(config)

    assert manifest["record_id"].tolist() == ["slp01a", "slp01a", "slp01a", "slp01a"]
    assert manifest["source_url"].tolist() == [
        "https://physionet.org/files/slpdb/1.0.0/slp01a.hea",
        "https://physionet.org/files/slpdb/1.0.0/slp01a.dat",
        "https://physionet.org/files/slpdb/1.0.0/slp01a.st",
        "https://physionet.org/files/slpdb/1.0.0/slp01a.ecg",
    ]
